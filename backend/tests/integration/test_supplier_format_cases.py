"""The har-pdf-v2 cases through the import-to-case path (docs/pilot/supplier-format.md).

Each set (fixtures/supplier-formats) is written as an `opsbridge-export/1` export and checked
by `export-check`. Every case is then opened and investigated from the export, rules only,
under the synthetic policy version its labels follow. What the case shows is compared with
its label:
- the fields read from the invoice, with the line each was read from;
- the outcome, next step and owner;
- the findings' codes, what the decisive one asks, and the fields the findings cite;
- whether every citation resolves (`status == "valid"`);
- for an invoice that must not be read, the problem that stopped it, in the case and in the
  preflight.

Differences found after a set's labels were frozen are listed in its errata file
(fixtures/supplier-formats/<set>-errata.yaml) and held as observed.

With OPSBRIDGE_FORMAT_RESULTS=<dir>, each set's observations are written to
<dir>/<corpus id>.json before anything is asserted, so a run on code without the layout's
mapping records what that code does (the baseline in docs/pilot/supplier-format.md).
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine

from opsbridge.config import REPO_ROOT, get_settings
from opsbridge.connectors.exports import ExportSource
from opsbridge.packs import PackRegistry
from opsbridge.pilot.export_check import check_export
from opsbridge.pilot.format_cases import (
    DEV,
    FRESH,
    ORG,
    FormatCase,
    load_errata,
    load_set,
    write_format_export,
)

from .stack import get, open_case
from .test_receiving_disposition import SYNTHETIC_POLICY, investigate, publish_synthetic_policy

pytestmark = pytest.mark.integration
T = f"/api/v1/tenants/{ORG}"
WHO = "furn-investigator"
STOPS = ("manual_review", "needs_information")


def _invoice_fields(st: dict[str, Any], case_id: str) -> dict[str, dict[str, list[str]]]:
    """record key -> field path -> [value, locator, status], from the case's invoice."""
    docs = get(st, WHO, f"{T}/cases/{case_id}/documents").json()["items"]
    read: dict[str, dict[str, list[str]]] = {}
    for doc in docs:
        latest = max(doc["versions"], key=lambda v: v["version_no"])
        detail = get(st, WHO, f"{T}/cases/{case_id}/documents/versions/{latest['version_id']}")
        for f in detail.json()["fields"]:
            if f["record_type"] == "invoice":
                read.setdefault(f["record_key"], {})[f["field_path"]] = [
                    f["original_value"], f["locator"], f["status"]
                ]  # fmt: skip
    return read


def _observe(
    st: dict[str, Any], c: FormatCase, preflight: dict[str, Any]
) -> tuple[dict[str, Any], list[tuple[str, str]]]:
    """What the case shows, and how it differs from its label: (check, what was seen)."""
    e = c.expected
    case_id = open_case(st, WHO, ORG, c.scenario.invoice.number)
    iv = investigate(st, case_id)
    rec = iv.get("recommendation") or {}
    findings = iv["findings"]
    codes = sorted(f["reason_code"] for f in findings)
    cited = {ev["field"] for f in findings for ev in f.get("evidence", [])}
    decisive = [f for f in findings if f["reason_code"] == e.finding]
    summary = decisive[0]["summary"] if decisive else ""
    read = _invoice_fields(st, case_id)
    key = c.scenario.invoice.number.upper()
    blocking = next((x["blocking"] for x in preflight["cases"] if x["invoice"] == key), None)
    own = [p["problem"] for p in preflight["problems"] if p["key"] == c.scenario.invoice.number]

    expected_fields = [(r, p, v) for r, fields in c.read.items() for p, v in fields.items()]
    values_ok = sum(
        1 for r, p, (v, _loc) in expected_fields if read.get(r, {}).get(p, [None])[0] == v
    )
    locators_ok = sum(
        1 for r, p, (_v, loc) in expected_fields if read.get(r, {}).get(p, [None, None])[1] == loc
    )
    next_action = f"{rec.get('decision')}:{rec.get('action_type')}" if rec else None
    checks: dict[str, Any] = {
        "fields": [values_ok, len(expected_fields)],
        "locators": [locators_ok, len(expected_fields)],
        "next_step": (iv["outcome"], next_action, rec.get("assignee_group"))
        == (e.outcome, e.next_action, e.owner),
        "escalated": iv["outcome"] in STOPS,
        "should_escalate": e.outcome in STOPS,
        "codes": codes == sorted(e.codes),
        "asks": any(a in summary for a in e.asks) if e.asks else None,
        "cites": set(e.cites) <= cited if e.cites else None,
        "citations": [sum(c_["status"] == "valid" for c_ in iv["citations"]), len(iv["citations"])],
        "stops": (
            any(e.stops in s for s in [summary, *own]) and any(e.stops in p for p in own)
            if e.stops
            else None
        ),
    }
    observed = {
        "id": c.id,
        "family": c.scenario.family,
        "invoice": c.scenario.invoice.number,
        "preflight": {"blocking": blocking, "problems": own},
        "read": read,
        "outcome": iv["outcome"],
        "next_action": next_action,
        "owner": rec.get("assignee_group"),
        "policy": iv.get("policy_ref"),
        "rules": iv.get("rules_version"),
        "codes": codes,
        "findings": [
            {
                "code": f["reason_code"],
                "summary": f["summary"],
                "cites": sorted({ev["field"] for ev in f.get("evidence", [])}),
            }
            for f in findings
        ],
        "checks": checks,
    }
    wrong = [
        (check, seen)
        for check, seen, bad in [
            ("fields", f"{values_ok}/{len(expected_fields)}", values_ok < len(expected_fields)),
            (
                "locators",
                f"{locators_ok}/{len(expected_fields)}",
                locators_ok < len(expected_fields),
            ),
            (
                "next_step",
                f"{(iv['outcome'], next_action, rec.get('assignee_group'))}",
                not checks["next_step"],
            ),
            ("codes", f"{codes}", not checks["codes"]),
            ("asks", f"{summary!r}", checks["asks"] is False),
            ("cites", f"{sorted(cited)}", checks["cites"] is False),
            ("stops", f"{[summary, *own]}", checks["stops"] is False),
            (
                "citations",
                f"{checks['citations']}",
                checks["citations"][0] != checks["citations"][1],
            ),
        ]
        if bad
    ]
    return observed, wrong


@pytest.mark.parametrize("path", [DEV, FRESH], ids=["dev", "fresh"])
def test_the_supplier_format_cases_from_export_to_case(
    stack: dict[str, Any], migrator_engine: Engine, tmp_path: Path, path: Path
) -> None:
    st = stack
    cases = load_set(path)
    assert (REPO_ROOT / cases.policy).resolve() == SYNTHETIC_POLICY.resolve()
    publish_synthetic_policy(migrator_engine)
    root = write_format_export(cases.cases, tmp_path, datetime.now(UTC) - timedelta(hours=1))
    pack = PackRegistry(get_settings().packs_dir).get("furniture")
    preflight = check_export(ExportSource(root), pack)

    deps = st["deps"]
    original = deps.purchasing_for
    deps.purchasing_for = lambda org: ExportSource(tmp_path / org)
    try:
        observed, wrong = [], []
        for c in cases.cases:
            seen, diff = _observe(st, c, preflight)
            observed.append(seen)
            wrong += [(c.id, check, what) for check, what in diff]
    finally:
        deps.purchasing_for = original

    out = os.environ.get("OPSBRIDGE_FORMAT_RESULTS")
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / f"{cases.corpus_id}.json").write_text(
            json.dumps({"corpus": cases.corpus_id, "cases": observed}, indent=2) + "\n",
            encoding="utf-8",
        )
    # A difference in the set's errata is held as observed; any other fails, and so does an
    # erratum whose case now agrees with its label (the entry is then out of date).
    errata = load_errata(path)
    unexpected = [
        f"{cid}: {check}: {what}" for cid, check, what in wrong if (cid, check) not in errata
    ]
    held = {(cid, check) for cid, check, _ in wrong}
    resolved = [
        f"{cid}: {check} agrees with its label; remove the erratum"
        for cid, check in errata
        if (cid, check) not in held
    ]
    assert not unexpected + resolved, "\n".join(unexpected + resolved)
