"""Phase 06B.2: page evidence tests, no AWS calls."""
import sys
from pathlib import Path
from copy import deepcopy

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lambdas" / "ocr"))
from expense_pages import normalize_expense_pages
from expense_results import ExpenseResultError, collect_expense_results
from unittest.mock import Mock


def field(kind="TOTAL", text="100", page=1):
    return {"Type": {"Text": kind, "Confidence": 98}, "ValueDetection": {"Text": text, "Confidence": 91}, "PageNumber": page}


def row(text="Widget", page=1):
    return {"LineItemExpenseFields": [field("ITEM", text, page), field("PRICE", "10", page)]}


def group(*rows, index=1):
    return {"LineItemGroupIndex": index, "LineItems": list(rows)}


def line(id="a", text="Total", page=1):
    return {"Id": id, "BlockType": "LINE", "Text": text, "Page": page}


def doc(index=1, fields=None, groups=None, blocks=None):
    return {"ExpenseIndex": index, "SummaryFields": fields or [], "LineItemGroups": groups or [], "Blocks": blocks or []}


def result(*docs, pages=2, **extra):
    return {"DocumentMetadata": {"Pages": pages}, "ExpenseDocuments": list(docs), **extra}


def test_separate_expense_indices_and_pages():
    out = normalize_expense_pages(result(doc(2, [field(page=2)]), doc(1, [field(page=1)])))
    assert [(p["expense_index"], p["page_number"]) for p in out["expense_pages"]] == [(1, 1), (2, 2)]
    assert out["review_required"] and "MULTIPLE_EXPENSE_INDICES" in out["review_reasons"]


def test_same_index_different_pages_not_merged():
    out = normalize_expense_pages(result(doc(fields=[field(text="100"), field(text="200", page=2)])))
    assert len(out["expense_pages"]) == 2
    assert out["review_required"]


def test_summary_candidates_and_confidence_preserved():
    f = field(); other = field(text="200")
    out = normalize_expense_pages(result(doc(fields=[f, other, deepcopy(f)]), pages=1))
    assert out["expense_pages"][0]["summary_fields"] == [f, other]
    assert out["expense_pages"][0]["summary_fields"][0]["ValueDetection"]["Confidence"] == 91
    assert "CONFLICTING_SUMMARY_VALUES" in out["review_reasons"]


def test_same_table_repeated_across_fragments_deduped_but_identical_rows_preserved():
    g = group(row(), row())
    out = normalize_expense_pages(result(doc(groups=[g]), doc(groups=[deepcopy(g)]), pages=1))
    groups = out["expense_pages"][0]["line_item_groups"]
    assert len(groups) == 1 and len(groups[0]["LineItems"]) == 2


def test_group_index_can_repeat_on_different_pages():
    out = normalize_expense_pages(result(doc(groups=[group(row(page=1)), group(row(page=2))])))
    assert len(out["expense_pages"]) == 2


def test_one_group_with_rows_on_two_pages():
    out = normalize_expense_pages(result(doc(groups=[group(row(page=1), row(page=2))])))
    assert [p["page_number"] for p in out["expense_pages"]] == [1, 2]


def test_conflicting_table_fails_closed():
    with pytest.raises(ExpenseResultError, match="Conflicting or split"):
        normalize_expense_pages(result(doc(groups=[group(row("A"))]), doc(groups=[group(row("B"))])))


def test_mixed_page_row_rejected():
    bad = {"LineItemExpenseFields": [field(page=1), field(page=2)]}
    with pytest.raises(ExpenseResultError, match="Ambiguous"):
        normalize_expense_pages(result(doc(groups=[group(bad)])))


def test_line_dedup_by_id_not_text_or_expense():
    a, b = line("a"), line("b")
    out = normalize_expense_pages(result(doc(1, [field()], blocks=[a, b]), doc(2, [field()], blocks=[a]), pages=1))
    assert [x["block_id"] for x in out["page_text"][0]["lines"]] == ["a", "b"]


def test_conflicting_line_id_rejected():
    with pytest.raises(ExpenseResultError, match="Conflicting line"):
        normalize_expense_pages(result(doc(fields=[field()], blocks=[line(), line(text="Different")])))


@pytest.mark.parametrize("page", [None, 0, 3, True])
def test_invalid_multipage_field_page_rejected(page):
    with pytest.raises(ExpenseResultError, match="page number"):
        normalize_expense_pages(result(doc(fields=[field(page=page)])))


def test_single_page_missing_page_can_be_inferred():
    out = normalize_expense_pages(result(doc(fields=[field(page=None)], blocks=[line(page=None)]), pages=1))
    assert out["expense_pages"][0]["page_number"] == 1
    assert not out["review_required"]


def test_page_without_financial_fields_flagged():
    out = normalize_expense_pages(result(doc(fields=[field()], blocks=[line(page=2)])))
    assert "PAGES_WITHOUT_EXPENSE_FIELDS" in out["review_reasons"]
    assert out["page_text"][1]["lines"]


def test_no_financial_fields_rejected():
    with pytest.raises(ExpenseResultError, match="No financial fields"):
        normalize_expense_pages(result(doc(blocks=[line()])))


@pytest.mark.parametrize("extra", [{"NextToken": "x"}, {"Warnings": [{"ErrorCode": "X"}]}, {"JobStatus": "PARTIAL_SUCCESS"}])
def test_incomplete_result_rejected(extra):
    with pytest.raises(ExpenseResultError, match="Incomplete"):
        normalize_expense_pages(result(doc(fields=[field()]), **extra))


def test_input_not_mutated():
    source = result(doc(fields=[field()], groups=[group(row())]))
    before = deepcopy(source)
    out = normalize_expense_pages(source)
    out["expense_pages"][0]["summary_fields"][0]["ValueDetection"]["Text"] = "changed"
    assert source == before


def test_collector_to_parser_with_two_api_pages():
    c = Mock()
    c.get_expense_analysis.side_effect = [
        result(doc(fields=[field()]), JobStatus="SUCCEEDED", NextToken="next"),
        result(doc(fields=[field(page=2)]), JobStatus="SUCCEEDED"),
    ]
    out = normalize_expense_pages(collect_expense_results(c, "job_1"))
    assert len(out["expense_pages"]) == 2 and out["review_required"]


def test_max_page_count_rejected():
    with pytest.raises(ExpenseResultError, match="document page count"):
        normalize_expense_pages(result(doc(fields=[field()]), pages=21))
