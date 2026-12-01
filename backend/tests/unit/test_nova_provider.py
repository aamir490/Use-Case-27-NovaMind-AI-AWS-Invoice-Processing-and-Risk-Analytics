"""Offline tests for the Nova extraction adapter and provider routing."""
import importlib.util
import io
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[2] / 'lambdas'
sys.path[:0] = [str(ROOT / 'ocr'), str(ROOT)]
import nova_provider as nova
from shared.exceptions import OCRError


def sample():
    summary = dict.fromkeys(nova.SUMMARY)
    summary.update(vendor_name='Demo Supplies', invoice_number='DEMO-001',
                   receipt_date='2026-11-29', subtotal='1000.00', tax='180.00',
                   total_amount='1180.00', cgst='90.00', sgst='90.00')
    row = dict.fromkeys(nova.ROW)
    row.update(item='Paper', price='1000.00', quantity='1')
    return {'document_count':1,'summary':summary,'line_items':[row],
            'text_lines':['Vendor: Demo Supplies','Invoice: DEMO-001','Date: 2026-11-29',
                          'Currency: INR','Paper 1 1000.00','Subtotal 1000.00',
                          'CGST 90.00','SGST 90.00','Tax 180.00','Total 1180.00']}


def test_contract():
    result, lines = nova._parse(json.dumps(sample()))
    assert result['total_amount'] == '1180.00'
    assert result['currency'] == 'INR'
    assert result['currency_details']['summary_minor']['total_amount'] == 118000
    assert result['ocr_confidence']['summary']['total_amount']['value_bps'] is None
    assert result['advanced_details']['summary']['cgst']['raw'] == '90.00'
    assert result['advanced_details']['summary']['sgst']['raw'] == '90.00'
    assert result['line_items'][0]['price'] == '1000.00'
    assert 'NOVA_UNCALIBRATED_EXTRACTION' in result['advanced_details']['review_reasons']
    assert lines == sample()['text_lines']


@pytest.mark.parametrize('mutation', ['number','count','invented','extra','control','duplicate'])
def test_reject_invalid(mutation):
    data = sample()
    if mutation == 'number': data['summary']['total_amount'] = 1180
    if mutation == 'count': data['document_count'] = 2
    if mutation == 'invented': data['summary']['vendor_name'] = 'Invented Vendor'
    if mutation == 'extra': data['summary']['confidence'] = 99
    if mutation == 'control': data['text_lines'].append('bad\x00')
    raw = json.dumps(data)
    if mutation == 'duplicate': raw = raw.replace('"document_count": 1', '"document_count": 1, "document_count": 1')
    with pytest.raises(ValueError): nova._parse(raw)


def test_missing_known_optional_field_recovers_as_null():
    data = sample(); data['summary'].pop('tax')
    invoice, _ = nova._parse(json.dumps(data))
    assert invoice['tax'] is None


def test_invalid_optional_field_is_quarantined_for_review():
    data = sample(); data['summary']['payment_terms'] = 'Invented optional value'
    invoice, _ = nova._parse(json.dumps(data))
    assert invoice['advanced_details']['status'] == 'REVIEW_REQUIRED'
    assert 'NOVA_OPTIONAL_FIELD_QUARANTINED:payment_terms' in invoice['advanced_details']['review_reasons']


def test_nepal_receipt_context_preserves_miti_and_vat_without_guessing_currency():
    data = sample()
    data['summary'].update(vendor_address='Narephat, Kathmandu', due_date='21/03/2081', vendor_gstin='610282856')
    data['text_lines'].remove('Currency: INR')
    data['text_lines'] += ['Narephat, Kathmandu', 'VAT Registration No : 610282856', 'Miti : 21/03/2081', 'NPR One hundred eighty-five only']
    invoice, _ = nova._parse(json.dumps(data))
    assert invoice['due_date'] is None
    assert invoice['document_context']['alternate_calendar_date'] == '21/03/2081'
    assert invoice['document_context']['tax_registration_number'] == '610282856'
    assert invoice['currency_details']['status'] == 'UNSUPPORTED'
    assert invoice['currency'] == 'UNKNOWN'
    assert 'vendor_gstin' not in invoice['advanced_details']['summary']


def test_nepal_context_does_not_override_explicit_currency_or_due_date():
    data = sample()
    data['summary'].update(vendor_address='Kathmandu', due_date='21/03/2081')
    data['text_lines'] += ['Kathmandu', 'VAT No. : 610282856', 'Miti : 21/03/2081', 'Due Date: 21/03/2081', 'Rs. One hundred only']
    invoice, _ = nova._parse(json.dumps(data))
    assert invoice['due_date'] == '21/03/2081'
    assert invoice['currency'] == 'INR'
    assert 'currency_hint' not in invoice['document_context']


def test_currency_conflict():
    data = sample(); data['text_lines'].append('Currency: USD')
    invoice, _ = nova._parse(json.dumps(data))
    assert invoice['currency'] == 'UNKNOWN'
    assert invoice['currency_details']['summary_minor']['total_amount'] is None


@pytest.fixture
def event():
    return {'bucket':'uploads','tenant_id':'t','invoice_id':'inv_20261129_abcdef12',
            's3_key':'invoices/t/inv_20261129_abcdef12.png','object_version':'v1',
            'job_id':'job_inv_20261129_abcdef12','execution_id':'a'*64}


def s3_response(version='v1', size=None):
    blob = b'\x89PNG\r\n\x1a\n' + b'test fixture'
    return {'ContentLength':len(blob) if size is None else size,
            'ContentType':'image/png','VersionId':version,'Body':io.BytesIO(blob)}


def response(stop='end_turn'):
    return {'stopReason':stop,'output':{'message':{'role':'assistant','content':[{'text':json.dumps(sample())}]}},
            'usage':{'inputTokens':123,'outputTokens':45,'totalTokens':168},'metrics':{'latencyMs':1000}}


def test_versioned_provider_call(event, capsys):
    s3=Mock(); s3.get_object.return_value=s3_response()
    runtime=Mock(); runtime.converse.return_value=response()
    invoice,_=nova.extract(event,'uploads',s3,runtime,None)
    s3.get_object.assert_called_once_with(Bucket='uploads',Key=event['s3_key'],VersionId='v1')
    runtime.converse.assert_called_once()
    assert invoice['ocr_provider']=='bedrock_nova'
    assert 'Demo Supplies' not in capsys.readouterr().out


@pytest.mark.parametrize('case',['oversize','version','tenant','tiff','deadline'])
def test_bad_input_no_inference(event,case):
    s3=Mock(); s3.get_object.return_value=s3_response()
    context=None
    if case=='oversize': s3.get_object.return_value=s3_response(size=4_000_000)
    if case=='version': s3.get_object.return_value=s3_response(version='v2')
    if case=='tenant': event['tenant_id']='other'
    if case=='tiff': event['s3_key']=event['s3_key'].replace('.png','.tiff')
    if case=='deadline': context=Mock(); context.get_remaining_time_in_millis.return_value=100
    runtime=Mock()
    with pytest.raises(OCRError): nova.extract(event,'uploads',s3,runtime,context)
    runtime.converse.assert_not_called()


def test_incomplete_response(event):
    s3=Mock(); s3.get_object.return_value=s3_response()
    runtime=Mock(); runtime.converse.return_value=response('max_tokens')
    with pytest.raises(OCRError): nova.extract(event,'uploads',s3,runtime,None)
    runtime.converse.assert_called_once()


def test_recoverable_validation_retries_once_when_time_permits(event):
    s3=Mock(); s3.get_object.return_value=s3_response()
    bad=response(); bad['output']['message']['content'][0]['text']='not-json'
    runtime=Mock(); runtime.converse.side_effect=[bad,response()]
    context=Mock(); context.get_remaining_time_in_millis.return_value=100_000
    invoice,_=nova.extract(event,'uploads',s3,runtime,context)
    assert invoice['invoice_number']=='DEMO-001'
    assert runtime.converse.call_count==2


def test_security_validation_never_retries_and_logs_only_reason_code(event,capsys):
    s3=Mock(); s3.get_object.return_value=s3_response()
    bad=response(); bad['output']['message']['content'][0]['text']='{"document_count":1,"document_count":1}'
    runtime=Mock(); runtime.converse.return_value=bad
    context=Mock(); context.get_remaining_time_in_millis.return_value=100_000
    with pytest.raises(OCRError): nova.extract(event,'uploads',s3,runtime,context)
    output=capsys.readouterr().out
    assert runtime.converse.call_count==1
    assert 'JSON_DUPLICATE_KEY' in output
    assert 'Demo Supplies' not in output and 'document_count' not in output


def test_handler_provider_routing(event,monkeypatch):
    for key,value in {'AWS_ACCESS_KEY_ID':'testing','AWS_SECRET_ACCESS_KEY':'testing',
                      'AWS_DEFAULT_REGION':'us-east-1','AWS_EC2_METADATA_DISABLED':'true',
                      'OCR_PROVIDER':'bedrock_nova','UPLOADS_BUCKET':'uploads'}.items():
        monkeypatch.setenv(key,value)
    spec=importlib.util.spec_from_file_location('nova_handler_test',ROOT/'ocr'/'handler.py')
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    monkeypatch.setattr(mod,'update_job_status',Mock())
    monkeypatch.setattr(mod,'textract',Mock())
    s3=Mock(); s3.get_object.return_value=s3_response()
    runtime=Mock(); runtime.converse.return_value=response()
    monkeypatch.setattr(mod,'_nova_clients',lambda:(s3,runtime))
    output=mod.handler(event,None)
    assert output['ocr_data']['total_amount']=='1180.00'
    assert output['object_version']=='v1'
    mod.textract.analyze_expense.assert_not_called()
    mod.update_job_status.assert_called_once()
    # A different bucket fails before inference.
    with pytest.raises(OCRError): mod.handler({**event,'bucket':'other'},None)
    runtime.converse.assert_called_once()


def test_review_required():
    from shared.quality_assessment import assess_quality
    result,_=nova._parse(json.dumps(sample()))
    assert assess_quality(result)['status']=='REVIEW_REQUIRED'


@pytest.mark.parametrize('ext,mime,blob,kind,fmt',[
    ('.jpg','image/jpeg',b'\xff\xd8\xfffixture','image','jpeg'),
    ('.pdf','application/pdf',b'%PDF-1.4\n1 0 obj <</Type /Page>> endobj','document','pdf'),
])
def test_provider_content_shapes(event,ext,mime,blob,kind,fmt):
    event['s3_key']=event['s3_key'].replace('.png',ext)
    s3=Mock(); s3.get_object.return_value={'ContentLength':len(blob),'VersionId':'v1','ContentType':mime,'Body':io.BytesIO(blob)}
    result=nova._content(event,'uploads',s3)
    assert result[kind]['format']==fmt
    assert result[kind]['source']['bytes']==blob


def test_provider_error_no_replay(event,capsys):
    from botocore.exceptions import ClientError
    s3=Mock(); s3.get_object.return_value=s3_response()
    runtime=Mock(); runtime.converse.side_effect=ClientError({'Error':{'Code':'ThrottlingException','Message':'private document text'}},'Converse')
    with pytest.raises(OCRError): nova.extract(event,'uploads',s3,runtime,None)
    runtime.converse.assert_called_once()
    assert 'private document text' not in capsys.readouterr().out


@pytest.mark.parametrize("language", ["json", ""])
def test_markdown_json_wrapper(language):
    raw = "```" + language + "\n" + json.dumps(sample()) + "\n```"
    result, lines = nova._parse(raw)
    assert result["total_amount"] == "1180.00"
    assert result["currency"] == "INR"
    assert lines == sample()["text_lines"]


@pytest.mark.parametrize("prefix,suffix", [
    ("Unexpected prose\n", ""),
    ("", "\nUnexpected prose"),
])
def test_reject_prose_outside_json_wrapper(prefix, suffix):
    raw = prefix + "```json\n" + json.dumps(sample()) + "\n```" + suffix
    with pytest.raises(ValueError):
        nova._parse(raw)


def test_fenced_json_duplicate_keys_rejected():
    raw = json.dumps(sample()).replace(
        '"document_count": 1',
        '"document_count": 1, "document_count": 1'
    )
    with pytest.raises(ValueError):
        nova._parse("```json\n" + raw + "\n```")


def test_fenced_json_invalid_evidence_rejected():
    data = sample()
    data["summary"]["vendor_name"] = "Invented Vendor"
    with pytest.raises(ValueError):
        nova._parse("```json\n" + json.dumps(data) + "\n```")
