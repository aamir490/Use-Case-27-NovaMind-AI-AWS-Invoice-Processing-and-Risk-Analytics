"""Page-aware expense result normalization; no automatic invoice merging.

Consumes the complete result from collect_expense_results. The output is
an intermediate in-memory representation, not a Step Functions payload.
"""
from copy import deepcopy
from expense_results import ExpenseResultError


def _positive(value, label, maximum=None):
    if type(value) is not int or value < 1 or (maximum is not None and value > maximum):
        raise ExpenseResultError(f"Invalid {label}")
    return value


def _objects(value, label):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ExpenseResultError(f"Invalid {label}")
    return value


def _page(value, page_count):
    # Only infer the page when the document has exactly one page.
    return _positive(1 if value is None and page_count == 1 else value,
                     "page number", page_count)


def _field_page(field, page_count):
    kind = field.get("Type")
    detection = field.get("ValueDetection")
    if (not isinstance(kind, dict) or not isinstance(kind.get("Text"), str)
            or not kind["Text"].strip() or not isinstance(detection, dict)
            or not isinstance(detection.get("Text"), str)):
        raise ExpenseResultError("Invalid expense field")
    return _page(field.get("PageNumber"), page_count)


def normalize_expense_pages(result, *, max_pages=20):
    """Keep each (ExpenseIndex, page) independent and retain raw field evidence.

    Repeated identical indexed tables are deduplicated; conflicting or split
    tables with the same index on a page are rejected rather than guessed at.
    Identical rows within a table are preserved. LINE blocks are deduplicated
    by stable block ID, not by text. Page text is document-wide evidence and
    must not be attributed to a particular invoice without reconciliation.
    """
    _positive(max_pages, "maximum page count")
    if not isinstance(result, dict) or not isinstance(result.get("DocumentMetadata"), dict):
        raise ExpenseResultError("Missing document metadata")
    count = _positive(result["DocumentMetadata"].get("Pages"), "document page count", max_pages)
    if result.get("Warnings") or result.get("JobStatus", "SUCCEEDED") != "SUCCEEDED" or result.get("NextToken"):
        raise ExpenseResultError("Incomplete expense result")
    fragments = _objects(result.get("ExpenseDocuments"), "expense documents")
    records, tables, blocks = {}, {}, {}
    page_lines = {p: [] for p in range(1, count + 1)}

    def record(index, page):
        return records.setdefault((index, page), {
            "expense_index": index, "page_number": page,
            "summary_fields": [], "line_item_groups": [],
        })

    for fragment in fragments:
        index = _positive(fragment.get("ExpenseIndex"), "expense index")
        for field in _objects(fragment.get("SummaryFields", []), "summary fields"):
            entry = record(index, _field_page(field, count))
            # Summary fields are candidates, not amounts to be summed.
            if field not in entry["summary_fields"]:
                entry["summary_fields"].append(deepcopy(field))
        for group in _objects(fragment.get("LineItemGroups", []), "line item groups"):
            group_index = _positive(group.get("LineItemGroupIndex"), "line item group index")
            rows = _objects(group.get("LineItems"), "line items")
            if not rows:
                raise ExpenseResultError("Empty line item group")
            per_page = {}
            for row in rows:
                fields = _objects(row.get("LineItemExpenseFields"), "line item fields")
                pages = {_field_page(field, count) for field in fields}
                if len(pages) != 1:
                    raise ExpenseResultError("Ambiguous line item page")
                page = pages.pop()
                per_page.setdefault(page, []).append(deepcopy(row))
            for page, page_rows in per_page.items():
                key = (index, page, group_index)
                if key in tables:
                    if tables[key] != page_rows:
                        raise ExpenseResultError("Conflicting or split line item group")
                    continue
                tables[key] = page_rows
                record(index, page)["line_item_groups"].append({
                    "LineItemGroupIndex": group_index, "LineItems": page_rows,
                })
        for block in _objects(fragment.get("Blocks", []), "blocks"):
            if block.get("BlockType") != "LINE":
                continue
            page = _page(block.get("Page"), count)
            block_id, text = block.get("Id"), block.get("Text")
            if not isinstance(block_id, str) or not block_id.strip() or not isinstance(text, str):
                raise ExpenseResultError("Invalid line block identity or text")
            evidence = (page, text, block.get("Geometry"))
            if block_id in blocks:
                if blocks[block_id] != evidence:
                    raise ExpenseResultError("Conflicting line block identity")
                continue
            blocks[block_id] = evidence
            if text.strip():
                page_lines[page].append({"block_id": block_id, "text": text})
    if not records:
        raise ExpenseResultError("No financial fields detected")
    indices = {index for index, _ in records}
    covered = {page for _, page in records}
    reasons = []
    if count > 1:
        reasons.append("MULTI_PAGE_RECONCILIATION_REQUIRED")
    if len(indices) > 1:
        reasons.append("MULTIPLE_EXPENSE_INDICES")
    if len(covered) != count:
        reasons.append("PAGES_WITHOUT_EXPENSE_FIELDS")
    for entry in records.values():
        candidates = {}
        for field in entry["summary_fields"]:
            kind, value = field["Type"]["Text"], field["ValueDetection"]["Text"].strip()
            if value:
                candidates.setdefault(kind, set()).add(value)
        if any(len(values) > 1 for values in candidates.values()):
            reasons.append("CONFLICTING_SUMMARY_VALUES")
            break
    return {
        "page_count": count,
        "expense_pages": [records[key] for key in sorted(records)],
        "page_text": [{"page_number": p, "lines": lines} for p, lines in page_lines.items()],
        "review_required": bool(reasons),
        "review_reasons": reasons,
    }
