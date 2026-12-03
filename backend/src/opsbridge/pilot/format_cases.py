"""Synthetic cases for onboarding one supplier invoice layout, `har-pdf-v2`
(docs/pilot/supplier-format.md).

Two sets, both written before the layout had a mapping:
- `fixtures/supplier-formats/har-pdf-v2-dev.yaml`: the cases the mapping was written and
  tuned against;
- `fixtures/supplier-formats/har-pdf-v2-fresh.yaml`: cases kept apart for measurement,
  labelled before the first evaluation run and not used for tuning. Their results are
  reported apart from the development cases'.

Each case is a receiving-pack case (pilot/receiving_pack.py): a scenario in the frozen
scenario format, whose own renderer prints the invoice (layout v2 is `har-pdf-v2`), plus
receipts with their reasons and receiving events. Onboarding a layout needs three more
things per case:
- `invoice_text`: the invoice as the supplier prints it, line by line, where the frozen
  renderer cannot print the case (an ambiguous PO reference, a blank unit, a line cut short).
  It replaces the rendered invoice;
- `read`: the fields the invoice must yield, by record, each with its value and the line it
  is read from. Only what the document prints is listed. Empty when the invoice must not be
  read, and then `expected.stops` names a problem the reading must report;
- the outcome, findings, next step and owner (receiving_pack.Expected), and what the case's
  findings must ask and cite.

Labels are written by hand from the policy the measurement runs under,
fixtures/receiving/furniture-ap-v3-synthetic.yaml (a labelled synthetic version that names a
disposition owner), and from rules opsbridge-rules/1.4.0 as docs/receiving-disposition.md
describes them. They were written by the author of the mapping, not by an independent
reviewer. Everything here is synthetic: no supplier, customer or document is real.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from opsbridge.config import REPO_ROOT
from opsbridge.simulator.minipdf import text_pdf
from opsbridge.simulator.scenarios import Record

from .receiving_pack import Case, Expected, render_case

FORMATS = REPO_ROOT / "fixtures" / "supplier-formats"
DEV = FORMATS / "har-pdf-v2-dev.yaml"
FRESH = FORMATS / "har-pdf-v2-fresh.yaml"
ORG = "demo-furniture"
SOURCE_SYSTEM = "OpsBridge synthetic supplier-format cases (not a customer export)"

# record key -> field path -> (value, locator), as the mapping stores them
Read = dict[str, dict[str, tuple[str, str]]]


class FormatExpected(Expected):
    finding: str | None = None  # the decisive finding's reason code
    asks: list[str] = Field(default_factory=list)  # its summary contains one of these
    cites: list[str] = Field(default_factory=list)  # fields the case's findings must cite
    stops: str | None = None  # the invoice is not read, and a problem contains this


class FormatCase(Case):
    invoice_text: list[str] | None = None
    read: Read = Field(default_factory=dict)
    expected: FormatExpected


class FormatSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    corpus_id: str
    policy: str  # the policy file the labels were written from, relative to the repository
    cases: list[FormatCase]


def load_set(path: Path) -> FormatSet:
    found = FormatSet.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    ids = [c.id for c in found.cases]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path.name}: duplicate case ids")
    for c in found.cases:
        if bool(c.read) == bool(c.expected.stops):
            raise ValueError(f"{c.id}: give either the fields it must read or why it stops")
    return found


def render_format_case(c: FormatCase) -> list[Record]:
    """The case's records; a printed invoice replaces the rendered one."""
    records = render_case(c)
    if c.invoice_text is None:
        return records
    pdf = text_pdf([c.invoice_text])
    return [
        (col, key, pdf, "application/pdf", po) if col == "invoices" else (col, key, body, ct, po)
        for col, key, body, ct, po in records
    ]


def write_format_export(cases: list[FormatCase], out: Path, extracted_at: datetime) -> Path:
    """The cases as an `opsbridge-export/1` export under `out`/demo-furniture."""
    from .rehearsal import write_export

    records = [r for c in cases for r in render_format_case(c)]
    return write_export(records, out / ORG, SOURCE_SYSTEM, extracted_at)
