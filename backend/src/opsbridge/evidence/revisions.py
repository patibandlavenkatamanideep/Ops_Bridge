"""How a revised document's records pair with the previous version's
(docs/receiving-disposition.md, section 7).

A record's stored key says where it sat in the source: a JSON index, a CSV row, a PDF line. A
revision that inserts or removes a line moves every later one, so pairing by that key shows
every later line as changed. Records are paired instead by what the document says they are:
the identifiers the canonical model reads (a PO or invoice line number, the PO line a receipt
row is for, an event's ID), and a line within the record it belongs to. Records that share a
name, such as the rows of one PO line's receipts, returns and rejections, pair identical rows
first and the rest in their order of appearance; so do records whose identifiers could not be
read. A document that renumbers its lines is read as it says: line 2 is whatever it now calls
line 2.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

# (record type, record key, field path) -> the value as the source delivered it
Values = dict[tuple[str, str, str], str | None]

# Per field prefix (mapping.py): how a record is named, and from which of its fields.
_NAMES: dict[str, tuple[str, tuple[str, ...]]] = {
    "purchase_order": ("purchase order {}", ("purchase_order.po_number",)),
    "po_line": ("line {}", ("po_line.line_number",)),
    "invoice": ("invoice {}", ("invoice.invoice_number",)),
    "invoice_line": ("line {}", ("invoice_line.line_number",)),
    "goods_receipt": ("goods receipt {}", ("goods_receipt.receipt_number",)),
    "receipt_line": ("PO line {}", ("receipt_line.po_line_number",)),
    "allocation": (
        "allocation of {} to {} line {}",
        ("allocation.invoice_number", "allocation.po_number", "allocation.po_line_number"),
    ),
    "receiving_event": ("receiving event {}", ("receiving_event.event_id",)),
}
_LINES = frozenset({"po_line", "invoice_line", "receipt_line"})


@dataclass(frozen=True)
class _Record:
    record_type: str
    key: str
    fields: dict[str, str | None]

    @property
    def prefix(self) -> str:
        prefixes = {path.split(".", 1)[0] for path in self.fields}
        return prefixes.pop() if len(prefixes) == 1 else ""

    def ids(self) -> tuple[str | None, ...] | None:
        """The values that name this record, or None when it has no complete name."""
        if self.prefix not in _NAMES:
            return None
        ids = tuple(self.fields.get(f) for f in _NAMES[self.prefix][1])
        return None if None in ids else ids


def _natural(key: str) -> tuple[Any, ...]:
    """Keys ordered as positions: `line[2]` before `line[10]`, `row9` before `row10`."""
    return tuple(int(p) if i % 2 else p for i, p in enumerate(re.split(r"(\d+)", key)))


def _records(values: Values) -> list[_Record]:
    grouped: dict[tuple[str, str], dict[str, str | None]] = {}
    for (record_type, key, path), value in values.items():
        grouped.setdefault((record_type, key), {})[path] = value
    return sorted(
        (_Record(rt, key, fields) for (rt, key), fields in grouped.items()),
        key=lambda r: (r.record_type, _natural(r.key)),
    )


def _parent(line: _Record, headers: list[_Record]) -> _Record | None:
    """The record a line belongs to: the one whose key its own key extends (mapping.py)."""
    return max(
        (
            h
            for h in headers
            if h.record_type == line.record_type
            and line.key.startswith(h.key)
            and line.key[len(h.key) : len(h.key) + 1] in (".", ":")
        ),
        key=lambda h: len(h.key),
        default=None,
    )


def _label(record: _Record, parent: str | None, entry: int | None) -> str:
    ids = record.ids()
    if ids is None:
        noun = (record.prefix or record.record_type).replace("_", " ")
        own = f"{noun} ({record.key})"
    else:
        own = _NAMES[record.prefix][0].format(*ids)
        if entry is not None:
            own += f" (entry {entry + 1})"
    return f"{parent}, {own}" if parent else own


Named = tuple[_Record, str]  # a record and its label


def _named(values: Values) -> dict[tuple[Any, ...], list[Named]]:
    """A version's records grouped by name, each group in document order, with labels a
    reviewer can read. Records are named first, then lines within them."""
    records = _records(values)
    headers = [r for r in records if r.prefix not in _LINES]
    lines = [r for r in records if r.prefix in _LINES]
    # Within this version a record is its name and its place among records of that name.
    within: dict[tuple[str, str], tuple[Any, ...]] = {}
    labels: dict[tuple[str, str], str] = {}
    out: dict[tuple[Any, ...], list[Named]] = {}
    for group in (headers, lines):
        bases = []
        for r in group:
            parent = _parent(r, headers) if r.prefix in _LINES else None
            at = (parent.record_type, parent.key) if parent else None
            base = (r.record_type, r.prefix, within.get(at) if at else None, r.ids())
            bases.append((r, base, labels.get(at) if at else None))
        counts = Counter(base for _, base, _ in bases)
        seen: Counter[tuple[Any, ...]] = Counter()
        for r, base, parent_label in bases:
            n = seen[base]
            seen[base] += 1
            label = _label(r, parent_label, n if counts[base] > 1 else None)
            within[(r.record_type, r.key)] = (*base, n)
            labels[(r.record_type, r.key)] = label
            out.setdefault(base, []).append((r, label))
    return out


def labels(values: Values) -> dict[tuple[str, str], str]:
    """(record type, record key) -> the record's label, for one version's values."""
    return {
        (r.record_type, r.key): label for group in _named(values).values() for r, label in group
    }


Pair = tuple[Named | None, Named | None]  # (in the older version, in the newer); never both None


def _pairs(old: list[Named], new: list[Named]) -> list[Pair]:
    """Records of one name in two versions: identical ones pair first and show nothing; the
    rest pair in order, and what is left over was added or removed."""
    unmatched = list(old)
    changed = []
    for item in new:
        same = next((i for i, o in enumerate(unmatched) if o[0].fields == item[0].fields), None)
        if same is None:
            changed.append(item)
        else:
            unmatched.pop(same)
    k = min(len(unmatched), len(changed))
    return [
        *zip(unmatched[:k], changed[:k], strict=True),
        *((o, None) for o in unmatched[k:]),
        *((None, n) for n in changed[k:]),
    ]


def _shown(pair: Pair) -> Named:
    """The side a pair is shown by: the newer version's record, or the removed one."""
    named = pair[1] or pair[0]
    assert named is not None
    return named


def differences(before: Values, after: Values) -> list[dict[str, Any]]:
    """The fields whose value differs between two versions of a document, records paired by
    name: the newer version's records in their order, then those only the older one has. A
    record added or removed lists each of its fields, with no value on the other side."""
    old, new = _named(before), _named(after)
    pairs = [
        p for base in old.keys() | new.keys() for p in _pairs(old.get(base, []), new.get(base, []))
    ]

    def order(pair: Pair) -> tuple[Any, ...]:
        record = _shown(pair)[0]
        return (record.record_type, pair[1] is None, _natural(record.key))

    rows: list[dict[str, Any]] = []
    for pair in sorted(pairs, key=order):
        was, now = pair
        b = was[0].fields if was else {}
        a = now[0].fields if now else {}
        record, label = _shown(pair)
        rows.extend(
            {
                "record_type": record.record_type,
                "record_key": record.key,
                "record": label,
                "field_path": path,
                "before": b.get(path),
                "after": a.get(path),
            }
            for path in sorted(b.keys() | a.keys())
            if b.get(path) != a.get(path)
        )
    return rows
