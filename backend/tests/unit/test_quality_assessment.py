"""Quality evidence policy tests with synthetic invoice data and mocked persistence."""
import copy
import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock
import pytest
from boto3.dynamodb.types import TypeSerializer

LAMBDAS = Path(__file__).resolve().parents[2] / 'lambdas'
sys.path.insert(0, str(LAMBDAS))
sys.path.insert(0, str(LAMBDAS / 'ocr'))
from shared.quality_assessment import assess_quality
from ocr_parser import parse_expense_document


def field(kind, raw, confidence=99):
    return {'Type': {'Text': kind, 'Confidence': 99}, 'ValueDetection': {'Text': raw, 'Confidence': confidence}}


def invoice():
    doc = {'SummaryFields': [field('INVOICE_RECEIPT_ID','INV-1'), field('VENDOR_NAME','Vendor'),
                            field('INVOICE_RECEIPT_DATE','2026-01-01'), field('TOTAL','INR 10.00')],
           'LineItemGroups': [{'LineItems': [{'LineItemExpenseFields': [field('ITEM','Widget'), field('PRICE','INR 10.00')]}]}]}
    return parse_expense_document({'ExpenseDocuments':[doc]})[0]


def codes(result):
    return {x['code'] for x in result['issues']}


def test_nova_confidence_consolidated_but_review_is_mandatory():
    data = invoice()
    data['ocr_provider'] = 'bedrock_nova'
    for entry in [*data['ocr_confidence']['summary'].values(),
                  *(e for row in data['ocr_confidence']['line_items'] for e in row.values()),
                  *data['advanced_details']['summary'].values(),
                  *(e for row in data['advanced_details']['line_items'] for e in row['fields'].values())]:
        for key in ('value_bps', 'type_bps', 'label_bps'):
            entry[key] = None
    data['advanced_details']['review_reasons'] = ['NOVA_UNCALIBRATED_EXTRACTION']
    out = assess_quality(data)
    assert out['status'] == 'REVIEW_REQUIRED'
    assert 'NOVA_UNCALIBRATED_EXTRACTION' in codes(out)
    assert not any('MISSING_VALUE_CONFIDENCE' == x or 'MISSING_TYPE_CONFIDENCE' == x for x in codes(out))
    data['ocr_confidence']['summary']['vendor_name']['conflict'] = True
    assert 'CONFLICTING_VALUE' in codes(assess_quality(data))


def test_valid_evidence_not_approval():
    data = invoice(); snapshot = copy.deepcopy(data)
    out = assess_quality(data)
    assert out == {'schema_version':1,'status':'NO_FLAGS','threshold_bps':9000,'issue_count':0,'issues':[], 'issues_truncated':False}
    assert data == snapshot
    TypeSerializer().serialize(out)


@pytest.mark.parametrize('key', ['invoice_number','vendor_name','receipt_date','total_amount'])
def test_missing_required(key):
    data = invoice(); data[key] = None
    out = assess_quality(data)
    assert {'code':'MISSING_FIELD','field':key} in out['issues']
    assert out['status'] == 'REVIEW_REQUIRED'


@pytest.mark.parametrize('value,expected', [(9000,None),(8999,'LOW_VALUE_CONFIDENCE'),(0,'LOW_VALUE_CONFIDENCE'),(None,'MISSING_VALUE_CONFIDENCE'),(True,'MISSING_VALUE_CONFIDENCE'),(10001,'MISSING_VALUE_CONFIDENCE'),(-1,'MISSING_VALUE_CONFIDENCE')])
def test_threshold(value, expected):
    data = invoice(); data['ocr_confidence']['summary']['total_amount']['value_bps'] = value
    out = assess_quality(data)
    if expected:
        assert expected in codes(out)
    else:
        assert out['status'] == 'NO_FLAGS'


@pytest.mark.parametrize('mutation,expected', [('conflict','CONFLICTING_VALUE'),('type','LOW_TYPE_CONFIDENCE'),('label','LOW_OR_INVALID_LABEL_CONFIDENCE')])
def test_confidence_dimensions(mutation,expected):
    data = invoice(); ev=data['ocr_confidence']['summary']['vendor_name']
    ev[{'conflict':'conflict','type':'type_bps','label':'label_bps'}[mutation]] = True if mutation=='conflict' else 8999
    assert expected in codes(assess_quality(data))


@pytest.mark.parametrize('status', ['UNKNOWN','CONFLICT','UNSUPPORTED','LOW_CONFIDENCE'])
def test_currency_status(status):
    data = invoice(); data['currency_details']['status']=status
    assert 'CURRENCY_NOT_RESOLVED' in codes(assess_quality(data))


def test_currency_flags_and_invalid_amount():
    data=invoice(); data['currency_details']['review_reasons']=['INVALID_AMOUNT_FORMAT']; data['currency_details']['summary_minor']['total_amount']=None
    assert {'CURRENCY_REVIEW_FLAGS','AMOUNT_NOT_NORMALIZED'} <= codes(assess_quality(data))


def test_missing_evidence_legacy():
    out = assess_quality({'invoice_number':'x'})
    assert {'OCR_EVIDENCE_UNAVAILABLE','CURRENCY_NOT_RESOLVED','ADVANCED_EVIDENCE_REVIEW'} <= codes(out)
    assert out['status']=='REVIEW_REQUIRED'


def test_document_count():
    data=invoice(); data['ocr_confidence']['expense_document_count']=2
    assert 'EXPENSE_DOCUMENT_COUNT_NOT_ONE' in codes(assess_quality(data))


def test_rows_misaligned():
    data=invoice(); data['ocr_confidence']['line_items']=[]; data['currency_details']['line_item_price_minor']=[]
    assert {'LINE_ITEM_EVIDENCE_MISMATCH','LINE_ITEM_AMOUNT_MISMATCH','AMOUNT_NOT_NORMALIZED'} <= codes(assess_quality(data))


def test_advanced_flags_and_mapping():
    data=invoice(); data['advanced_details']['review_reasons']=['ROW_NOT_IN_LEGACY_ITEMS']; data['advanced_details']['line_items'][0]['legacy_row_index']=None
    assert {'ADVANCED_EVIDENCE_REVIEW','ADVANCED_ROW_NOT_MAPPED','ADVANCED_ROW_MAPPING_MISMATCH'} <= codes(assess_quality(data))


def test_advanced_low_confidence():
    data=invoice(); data['advanced_details']['line_items'][0]['fields']['unit_price']={'raw':'10','value_bps':6000,'type_bps':9900,'label_bps':None,'conflict':False}
    assert {'code':'LOW_VALUE_CONFIDENCE','field':'advanced_details.line_items[0].unit_price'} in assess_quality(data)['issues']


def test_bounded_and_no_raw_text():
    data=invoice(); data['line_items']=[{'item':'PRIVATE','price':'PRIVATE'} for _ in range(100)]
    out=assess_quality(data)
    assert len(out['issues'])==64 and out['issues_truncated'] and out['issue_count']>64
    assert 'PRIVATE' not in str(out)
    TypeSerializer().serialize(out)


@pytest.mark.parametrize('low', [False,True])
def test_store_persists_assessment_without_changing_risk(monkeypatch,low):
    spec=importlib.util.spec_from_file_location('quality_store', LAMBDAS/'store_results/handler.py')
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    data=invoice()
    if low: data['ocr_confidence']['summary']['total_amount']['value_bps']=2000
    for key,val in {'get_invoice':Mock(return_value=None),'update_job_status':Mock(), '_save_text_to_s3':Mock(return_value=''), '_publish_event':Mock(), 'complete_processing_job':Mock(return_value=True)}.items():
        monkeypatch.setattr(m,key,val)
    m.handler({'invoice_id':'inv','tenant_id':'tenant','s3_key':'key','job_id':'job','execution_id':'exec','object_version':'v1','ocr_data':data,'risk_score':10,'risk_level':'LOW'},None)
    item=m.complete_processing_job.call_args.args[0]
    assert item['quality_assessment']['status']==('REVIEW_REQUIRED' if low else 'NO_FLAGS')
    assert item['status']=='COMPLETED' and item['risk_score']==10 and item['risk_level']=='LOW'
    TypeSerializer().serialize(item['quality_assessment'])
