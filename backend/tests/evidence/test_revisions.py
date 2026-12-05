"""A revised document's records pair by what the document says they are, not where they sit
(opsbridge/evidence/revisions.py; docs/receiving-disposition.md, section 7). The values come
from the furniture pack's own mapping, keyed as they are stored."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal

from opsbridge.canonical import sha256_bytes
from opsbridge.config import REPO_ROOT
from opsbridge.evidence.parsers import parse
from opsbridge.evidence.revisions import Values, differences, labels
from opsbridge.mapping import DocRef, RecordType, map_document
from opsbridge.packs import PackRegistry
from opsbridge.simulator.minipdf import text_pdf

FURNITURE = PackRegistry(REPO_ROOT / "packs").get("furniture")


def values(record_type: RecordType, body: bytes, ctype: str) -> Values:
    doc = DocRef(str(uuid.uuid4()), str(uuid.uuid4()), sha256_bytes(body))
    m = map_document(FURNITURE, record_type, parse(body, ctype), doc)
    assert m.ok, m.problems
    return {(f.record_type, f.record_key, f.field_path): f.value for f in m.fields}


def receipt(*rows: str) -> Values:
    head = "receipt_id,po_ref,po_line,received_on,qty,uom,movement,status"
    return values("goods_receipt", "\n".join([head, *rows, ""]).encode(), "text/csv")


def events(*rows: str) -> Values:
    head = "event_id,event,po_ref,po_line,qty,uom,occurred_on,receipt_id,reason"
    return values("receiving_event", "\n".join([head, *rows, ""]).encode(), "text/csv")


def invoice(*lines: tuple[int, int, str, str]) -> Values:
    """A furniture invoice PDF with these (line, PO line, quantity, unit price) lines."""
    rows, total = [], Decimal(0)
    for n, po_line, qty, price in lines:
        amount = Decimal(qty) * Decimal(price)
        total += amount
        rows.append(
            f"{n} | {po_line} | CH-1 | Chair | {qty} | EA | {price} | 0.00 | GOODS | {amount:.2f}"
        )
    text = [
        "ACME OFFICE FURNITURE - INVOICE", "Invoice No: INV-1", "Invoice Date: 2026-09-21",
        "Supplier: Acme Office Furniture", "Supplier ID: SUP-ACME", "PO Reference: PO-1",
        "Currency: USD", "",
        "Line | PO Line | SKU | Description | Qty | UoM | Unit Price | Discount | Type | Amount",
        *rows, "", f"Total: {total:.2f}",
    ]  # fmt: skip
    return values("invoice", text_pdf([text]), "application/pdf")


def purchase_order(quantities: list[str]) -> Values:
    lines = [
        {"line_no": i, "sku": f"SKU-{i}", "description": "Chair", "qty_ordered": q, "uom": "EA",
         "unit_price": "10.00", "discount": "0.00"}
        for i, q in enumerate(quantities, start=1)
    ]  # fmt: skip
    body = json.dumps(
        {"po_number": "PO-1", "supplier": {"id": "SUP-ACME", "name": "Acme"}, "currency": "USD",
         "status": "OPEN", "lines": lines}
    ).encode()  # fmt: skip
    return values("purchase_order", body, "application/json")


def shown(before: Values, after: Values) -> list[tuple[str, str, str | None, str | None]]:
    return [
        (d["record"], d["field_path"], d["before"], d["after"]) for d in differences(before, after)
    ]


def keys(v: Values) -> list[str]:
    return sorted({k for _, k, _ in v})


GR1 = "GR-1,PO-1,1,2026-09-20,7,EA,RECEIPT,ACCEPTED"
GR2 = "GR-1,PO-1,2,2026-09-20,3,EA,RECEIPT,ACCEPTED"
GR3 = "GR-1,PO-1,3,2026-09-20,5,EA,RECEIPT,ACCEPTED"


def test_a_row_inserted_above_shows_only_the_new_row() -> None:
    before, after = receipt(GR1, GR2), receipt(GR3, GR1, GR2)
    # Every existing row moved down one: by position, both would show as changed.
    assert keys(before) == [
        "goods_receipt:GR-1",
        "goods_receipt:GR-1:row2",
        "goods_receipt:GR-1:row3",
    ]
    assert "goods_receipt:GR-1:row4" in keys(after)
    assert shown(before, after) == [
        ("goods receipt GR-1, PO line 3", "receipt_line.kind", None, "receipt"),
        ("goods receipt GR-1, PO line 3", "receipt_line.po_line_number", None, "3"),
        ("goods receipt GR-1, PO line 3", "receipt_line.quantity", None, "5"),
        ("goods receipt GR-1, PO line 3", "receipt_line.status", None, "accepted"),
        ("goods receipt GR-1, PO line 3", "receipt_line.unit", None, "EA"),
    ]


def test_a_moved_row_whose_value_changed_is_compared_with_its_own_earlier_row() -> None:
    changed = GR2.replace(",3,EA", ",2,EA")
    assert [
        s for s in shown(receipt(GR1, GR2), receipt(GR3, GR1, changed)) if s[2] is not None
    ] == [("goods receipt GR-1, PO line 2", "receipt_line.quantity", "3", "2")]


def test_a_removed_row_lists_its_values_with_nothing_after() -> None:
    assert shown(receipt(GR1, GR2), receipt(GR2))[:1] == [
        ("goods receipt GR-1, PO line 1", "receipt_line.kind", "receipt", None)
    ]
    assert {s[0] for s in shown(receipt(GR1, GR2), receipt(GR2))} == {
        "goods receipt GR-1, PO line 1"
    }


def test_rows_for_the_same_po_line_pair_in_their_order() -> None:
    accepted = "GR-1,PO-1,1,2026-09-20,18,EA,RECEIPT,ACCEPTED"
    rejected = "GR-1,PO-1,1,2026-09-20,2,EA,RECEIPT,REJECTED"
    assert shown(
        receipt(accepted, rejected), receipt(accepted, rejected.replace(",2,", ",3,"))
    ) == [("goods receipt GR-1, PO line 1 (entry 2)", "receipt_line.quantity", "2", "3")]
    assert labels(receipt(accepted)) == {
        ("goods_receipt", "goods_receipt:GR-1"): "goods receipt GR-1",
        ("goods_receipt", "goods_receipt:GR-1:row2"): "goods receipt GR-1, PO line 1",
    }


def test_rows_for_the_same_po_line_that_did_not_change_stay_paired_when_one_is_inserted() -> None:
    """A return of 2 recorded above the accepted and rejected rows of the same PO line: in
    order alone, all three would pair with the wrong row. Identical rows pair first."""
    accepted = "GR-1,PO-1,1,2026-09-20,18,EA,RECEIPT,ACCEPTED"
    rejected = "GR-1,PO-1,1,2026-09-20,2,EA,RECEIPT,REJECTED"
    returned = "GR-1,PO-1,1,2026-09-20,2,EA,RETURN,ACCEPTED"
    assert {
        (s[0], s[2])
        for s in shown(receipt(accepted, rejected), receipt(returned, accepted, rejected))
    } == {("goods receipt GR-1, PO line 1 (entry 1)", None)}


def test_an_event_inserted_above_shows_only_the_new_event() -> None:
    rej = "REJ-1,REJECTED,PO-1,1,2,EA,2026-10-20,GR-1,damaged"
    ret = "RET-1,RETURNED,PO-1,1,2,EA,2026-10-22,,"
    assert keys(events(rej)) == ["receiving_event:0"]
    assert {(s[0], s[2]) for s in shown(events(rej), events(ret, rej))} == {
        ("receiving event RET-1", None)
    }


def test_an_invoice_line_printed_between_two_others_shows_only_that_line() -> None:
    before = invoice((1, 1, "5", "185.00"), (2, 2, "3", "90.00"))
    after = invoice((1, 1, "5", "185.00"), (3, 3, "1", "40.00"), (2, 2, "3", "90.00"))
    assert {(s[0], s[2]) for s in shown(before, after)} == {("invoice INV-1, line 3", None)}
    assert ("invoice INV-1, line 3", "invoice_line.quantity", None, "1") in shown(before, after)


def test_a_renumbered_line_is_read_as_the_document_numbers_it() -> None:
    """Line 2 is whatever the revision calls line 2: here a new line took the number."""
    before = invoice((1, 1, "5", "185.00"), (2, 2, "3", "90.00"))
    after = invoice((1, 1, "5", "185.00"), (2, 3, "1", "40.00"), (3, 2, "3", "90.00"))
    assert {s[0] for s in shown(before, after)} == {
        "invoice INV-1, line 2",
        "invoice INV-1, line 3",
    }
    assert ("invoice INV-1, line 2", "invoice_line.po_line_number", "2", "3") in shown(
        before, after
    )


def test_changes_follow_the_document_order_of_the_newer_version() -> None:
    before = purchase_order(["1"] * 11)
    after = purchase_order(["1", "2", *["1"] * 7, "3", "1"])
    assert shown(before, after) == [
        ("purchase order PO-1, line 2", "po_line.quantity", "1", "2"),
        ("purchase order PO-1, line 10", "po_line.quantity", "1", "3"),
    ]


def test_a_header_value_is_named_by_its_record() -> None:
    before, after = invoice((1, 1, "5", "185.00")), invoice((1, 1, "5", "185.00"))
    revised = {k: ("2026-09-22" if k[2] == "invoice.invoice_date" else v) for k, v in after.items()}
    assert shown(before, revised) == [
        ("invoice INV-1", "invoice.invoice_date", "2026-09-21", "2026-09-22")
    ]
