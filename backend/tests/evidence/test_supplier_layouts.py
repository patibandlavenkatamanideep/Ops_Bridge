"""Supplier layouts in a pack (docs/pilot/supplier-format.md): a second invoice layout,
har-pdf-v2, is chosen by what the document prints, read with every value's line, and refused
rather than guessed when a value is ambiguous, malformed or missing. A frozen evaluation reads
documents with the layouts onboarded by its freeze, so its recordings still reproduce."""

from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path

import pytest

from opsbridge.canonical import sha256_bytes
from opsbridge.config import REPO_ROOT
from opsbridge.evaluation import manifest as mf
from opsbridge.evidence.parsers import parse
from opsbridge.mapping import DocRef, MappingResult, PackSpec, map_document
from opsbridge.packs import PackRegistry
from opsbridge.pilot.format_cases import DEV, load_set, render_format_case
from opsbridge.simulator.minipdf import text_pdf
from opsbridge.simulator.scenarios import load_corpus, render

PACKS = PackRegistry(REPO_ROOT / "packs")
FURNITURE = PACKS.get("furniture")
ONBOARDED = date(2026, 12, 3)

HARBOR = [
    "TAX INVOICE",
    "Harbor Office Systems",
    "Document number: HOS-1    Date of issue: 05/11/2026",
    "Customer order: PO-1",
    "Supplier code: SUP-HAR",
    "Amounts in USD",
    "",
    "Pos  Article     Description               Qty    Unit  Price      Net",
    "1    CH-220     Ergonomic task chair         10  EA       220.00    2200.00",
    "",
    "Total due USD 2200.00",
]  # fmt: skip
ACME = [
    "ACME OFFICE FURNITURE INC - INVOICE",
    "Invoice No: INV-1",
    "Invoice Date: 2026-11-05",
    "Supplier: Acme Office Furniture Inc",
    "PO Reference: PO-1",
    "Currency: USD",
    "",
    "Line | PO Line | SKU | Description | Qty | UoM | Unit Price | Discount | Type | Amount",
    "1 | 1 | CH-100 | Task chair | 10 | EA | 185.00 | 0.00 | GOODS | 1850.00",
    "",
    "Total: 1850.00",
]  # fmt: skip


def read(lines: list[str], pack: PackSpec = FURNITURE) -> MappingResult:
    body = text_pdf([lines])
    doc = DocRef(str(uuid.uuid4()), str(uuid.uuid4()), sha256_bytes(body))
    return map_document(pack, "invoice", parse(body, "application/pdf"), doc)


def replaced(lines: list[str], old: str, *new: str) -> list[str]:
    i = lines.index(old)
    return [*lines[:i], *new, *lines[i + 1 :]]


def problems(m: MappingResult) -> str:
    return "; ".join(m.problems)


@pytest.mark.parametrize("case", load_set(DEV).cases, ids=lambda c: c.id)
def test_the_development_cases_read_each_printed_value_from_its_line(case) -> None:  # type: ignore[no-untyped-def]
    [(_c, _k, body, ctype, _po)] = [r for r in render_format_case(case) if r[0] == "invoices"]
    m = map_document(FURNITURE, "invoice", parse(body, ctype), DocRef("d", "v", "sha256:x"))
    got = {(f.record_key, f.field_path): (f.value, f.locator) for f in m.fields}
    if case.expected.stops:
        assert not m.invoices and case.expected.stops in problems(m)
        return
    assert m.ok and m.layout == "har-pdf-v2", m.problems
    for record, fields in case.read.items():
        for path, (value, locator) in fields.items():
            assert got[(record, path)] == (value, locator), (record, path)


def test_each_layout_is_chosen_by_what_the_document_prints() -> None:
    harbor, acme = read(HARBOR), read(ACME)
    assert (harbor.layout, acme.layout) == ("har-pdf-v2", None)
    assert harbor.ok and acme.ok, (harbor.problems, acme.problems)
    [h], [a] = harbor.invoices, acme.invoices
    assert (h.invoice_number, h.invoice_date, h.supplier_name, h.po_number) == (
        "HOS-1",
        date(2026, 11, 5),  # day-first, as the layout prints dates
        "Harbor Office Systems",
        "PO-1",
    )
    assert (h.lines[0].po_line_number, h.lines[0].item_code) == (None, "CH-220")
    # Not printed, so the pack's own statement and cited as such.
    defaults = {f.field_path: f.locator for f in harbor.fields if f.method == "pack_default"}
    assert defaults == {
        "invoice_line.discount_amount": "pack:default",
        "invoice_line.kind": "pack:default",
    }
    assert a.invoice_number == "INV-1"


def test_another_suppliers_tax_invoice_is_not_read_as_harbors() -> None:
    other = replaced(HARBOR, "Supplier code: SUP-HAR", "Supplier code: SUP-OTHER")
    m = read(other)
    assert m.layout is None and not m.invoices
    assert "missing invoice.invoice_number" in problems(m)


def test_a_document_two_layouts_detect_is_not_read() -> None:
    invoice = FURNITURE.sources["invoice"]
    [har] = invoice.layouts
    twice = invoice.model_copy(update={"layouts": [har, har.model_copy(update={"id": "copy"})]})
    pack = FURNITURE.model_copy(update={"sources": {**FURNITURE.sources, "invoice": twice}})
    m = read(HARBOR, pack)
    assert not m.invoices and not m.fields
    assert "matches more than one layout (har-pdf-v2, copy)" in problems(m)


def test_the_unlabelled_name_is_read_only_from_the_line_under_the_title() -> None:
    moved = [HARBOR[0], HARBOR[2], HARBOR[1], *HARBOR[3:]]  # a labelled line under the title
    m = read(moved)
    assert not m.invoices and "missing invoice.supplier_name" in problems(m)


def test_header_lines_that_disagree_are_not_read() -> None:
    twice = replaced(ACME, "PO Reference: PO-1", "PO Reference: PO-1", "PO Reference: PO-2")
    m = read(twice)
    assert not m.invoices
    assert (
        "invalid invoice.po_number: lines give different values: 'PO-1' at pdf:page=1;line=5; "
        "'PO-2' at pdf:page=1;line=6"
    ) in problems(m)
    same = replaced(ACME, "PO Reference: PO-1", "PO Reference: PO-1", "PO Reference: PO-1")
    assert read(same).ok  # the same value twice is not ambiguous
    totals = replaced(
        HARBOR, "Total due USD 2200.00", "Total due USD 2200.00", "Total due USD 2100.00"
    )
    assert "lines give different invoice totals" in problems(read(totals))


def test_a_po_reference_of_the_wrong_form_is_refused_not_cut() -> None:
    two = replaced(HARBOR, "Customer order: PO-1", "Customer order: PO-1 / PO-2")
    m = read(two)
    assert not m.invoices
    assert "'PO-1 / PO-2' at pdf:page=1;line=4 is not of the expected form" in problems(m)
    # No reference at all is allowed, as for Acme's layout: the case then asks for review.
    [inv] = read([x for x in HARBOR if not x.startswith("Customer order:")]).invoices
    assert inv.po_number is None


def test_a_line_in_the_table_that_cannot_be_read_stops_the_invoice() -> None:
    row = HARBOR[8]
    cut = replaced(HARBOR, row, row, "2    LP-35      Monitor arm, dual             8  EA")
    m = read(cut)  # the total still agrees with the first line alone
    assert not m.invoices
    assert "the line at pdf:page=1;line=9 in the line table could not be read" in problems(m)
    blank_article = replaced(HARBOR, row, "1" + " " * 15 + row[16:])
    [inv] = read(blank_article).invoices  # a blank column is missing, not borrowed
    assert (inv.lines[0].item_code, inv.lines[0].description) == (None, "Ergonomic task chair")
    no_heading = [x for x in HARBOR if not x.startswith("Pos ")]
    assert "the line table's heading was not found" in problems(read(no_heading))


def test_outside_a_declared_table_other_lines_are_not_lines() -> None:
    """Acme's layout declares no table, so a line that does not match is not a line, as before."""
    m = read(replaced(ACME, "Total: 1850.00", "Total: 1850.00", "Thank you for your order | 2026"))
    assert m.ok and len(m.invoices[0].lines) == 1


def test_a_net_that_is_not_quantity_times_price_stops_the_invoice() -> None:
    row = HARBOR[8].replace("2200.00", "2090.00")
    m = read(
        replaced(replaced(HARBOR, HARBOR[8], row), "Total due USD 2200.00", "Total due USD 2090.00")
    )
    assert not m.invoices and "line amount 2090.00 != 10 x 220.00 - 0" in problems(m)


def test_a_pack_read_as_of_a_day_has_only_the_layouts_onboarded_by_then() -> None:
    def layouts(day: date) -> list[str]:
        pack = PackRegistry(REPO_ROOT / "packs", layouts_as_of=day).get("furniture")
        return [x.id for x in pack.sources["invoice"].layouts]

    assert layouts(date(2026, 12, 2)) == []
    assert layouts(ONBOARDED) == ["har-pdf-v2"]
    assert (
        read(HARBOR, PackRegistry(REPO_ROOT / "packs", date(2026, 12, 2)).get("furniture")).layout
        is None
    )


def test_every_frozen_plan_reads_its_documents_without_the_new_layout() -> None:
    """The held-out recordings were made before har-pdf-v2 was onboarded: replayed with the
    layouts of their freeze, fur-heldout-218 to 221 read as they did (nothing)."""
    plans = {
        p.stem: mf.layouts_as_of(mf.load(p)) for p in (REPO_ROOT / "evals/manifests").glob("*.json")
    }
    assert plans == {
        "opsbridge-bench-v1": date(2026, 10, 15),
        "opsbridge-bench-v1-rerun": date(2026, 10, 30),
    }
    for day in plans.values():
        pack = PackRegistry(REPO_ROOT / "packs", layouts_as_of=day).get("furniture")
        assert pack.sources["invoice"].layouts == []


def test_today_only_the_har_pdf_v2_invoices_of_the_scenario_corpora_change() -> None:
    """Every invoice in the scenario corpora is read as before except the four held-out
    har-pdf-v2 invoices, which are now read. That is not held-out evidence: the layout was
    mapped after those cases were public (docs/pilot/supplier-format.md, section 5)."""
    then = PackRegistry(REPO_ROOT / "packs", layouts_as_of=date(2026, 10, 15)).get("furniture")
    changed = []
    for path in sorted((REPO_ROOT / "fixtures/scenarios").glob("*.yaml")):
        for s in load_corpus(Path(path)).scenarios:
            if s.pack != "furniture":
                continue
            [(_c, _k, body, ctype, _po)] = [r for r in render(s) if r[0] == "invoices"]
            parsed = parse(body, ctype)
            if parsed.status != "parsed":
                continue
            doc = DocRef("d", "v", sha256_bytes(body))
            now, before = (map_document(p, "invoice", parsed, doc) for p in (FURNITURE, then))
            if (now.fields, now.problems) != (before.fields, before.problems):
                changed.append(s.id)
    assert changed == ["fur-heldout-218", "fur-heldout-219", "fur-heldout-220", "fur-heldout-221"]
