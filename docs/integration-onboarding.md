# Integration onboarding

How to bring a new organization or system into OpsBridge without changing the core. Every
organization-specific detail lives in a pack, a policy, a tenant record and (for new
systems) an adapter behind an existing interface. `tests/portability/` fails if core code
names a specific organization.

## 1. Discovery (with the customer's AP lead)

- Which exceptions block invoices, and what the team does next for each (docs/discovery.md
  lists the questions). Who may approve what; whether separation of duties is required.
- Source systems and formats for purchase orders, goods receipts, invoices (structured
  export or supplier PDFs), prior invoice allocations and supplier messages.
- Tolerances, units and conversions, currencies, source precedence, approval lifetime,
  whether data may go to a hosted model (`data_routing`).
- 20+ past exceptions they can label independently (validation set), and a separate set for
  held-out evaluation.

## 2. Policy (`packs/<pack>/policies/<id>-v1.yaml`)

Write the matching rules as configuration: `supported_currencies`, `price_tolerance`
(absolute/percent, either/both, over-only/both), `quantity_tolerance`, `price_rounding`,
`unit_aliases`, `unit_conversions`, `source_precedence` (leave empty if the customer has no
rule — conflicts then escalate), `action_routes` with assignee groups and title templates,
`allowed_actions`, `approval`, `data_routing`. Policies are versioned by `effective_from`;
never edit a published version — add a new one. Schema: docs/data-contracts.md.

## 3. Pack mapping (`packs/<pack>/pack.yaml`)

For each record type, describe the native format: JSON paths, CSV columns, or regex groups
for text/PDF layouts, with transforms and value maps. Start from `packs/furniture` (JSON,
CSV, PDF text, email assertions) or `packs/it_hardware` (camelCase JSON). Rules of thumb:
mark fields `optional` only when the business truly allows them to be missing; enable
`amount_check` for invoice PDFs; one layout per supplier template — unknown layouts go to
manual review rather than being guessed.

A further supplier's PDF layout goes under the source's `layouts` (docs/data-contracts.md).
docs/pilot/supplier-format.md is a worked example (`har-pdf-v2`):
- detect it by what only that supplier's documents print;
- date it `onboarded`, so frozen evaluations keep reading without it;
- declare the line table, so an unreadable row stops the invoice instead of being skipped;
- state what the layout does not print as a pack `default`, which is cited as `pack:default`;
- refuse an ambiguous value (`must_match`, or lines that disagree) rather than take one.
Write the development and fresh cases with their expected fields and lines before the
mapping, and measure on the fresh ones only (`fixtures/supplier-formats/`).

Check with: `tests/evidence/test_mapping.py`-style tests on real (approved) or synthetic
samples in the customer's format, and `opsbridge eval-rules --corpus <their validation set>`.

## 4. Source system adapter

The workflow reads purchasing records through an adapter that implements the
`purchasing-source/1` contract (`connectors/source_contract.py`). Two implementations
exist: `PurchasingClient` (`connectors/purchasing.py`) talks to the simulator's API, and
`ExportSource` (`connectors/exports.py`) reads an export (see "Exports" below). For a real
system's API, implement the same two operations with a read-only service account:

- `fetch(collection, key)` returns the original bytes, content type and version (digests are
  taken over the bytes). It returns None only when the source says the record does not exist;
  outages, timeouts and server errors raise `SourceUnavailable` (the step is retried), and
  refused credentials, bad statuses, oversize or malformed bodies and redirects raise
  `SourceRecordInvalid`.
- `list_for_po(collection, po_number)` follows the source's pagination to the end and
  returns the keys it holds, the keys it reports deleted, voided or reversed (`withdrawn`),
  and whether the listing is complete. A failed page fails the listing; a cursor that does
  not advance is refused; reaching the adapter's page bound returns `complete=False`.
- `reads_live = True` only if every call reads what the system holds at that moment (no
  cache, no snapshot). Before a new external write the executor asks such an adapter whether
  the approved records are unchanged, by their bytes, and whether anything is new under the
  order. An adapter that is not live, an export among them, cannot answer, so external writes
  stay in review.

OpsBridge acts on those answers: a record the source no longer holds (reported withdrawn, a
404, or missing from a complete listing for its PO) stops being current and is marked "No
longer in the purchasing system"; an incomplete listing sends the case to manual review; each
investigation records when it read the source, and its result may be acted on for
`OPSBRIDGE_SOURCE_MAX_AGE_HOURS` (24) after that. Map the system's collections to the pack's
`collection` names, and the system's own deletion or reversal semantics (a reversal posted
as a separate movement, a voided status) to `withdrawn`. Wire the adapter in
`workflow/worker.py::build_investigation_deps` (`purchasing_for`).

The suite an adapter must pass is `tests/contracts/test_purchasing_source_contract.py`: run
it against the system's sandbox, replacing the simulator fixture with the adapter and the
store calls with the sandbox's way of creating, deleting and paging records, and add the
system's own cases (its pagination style, rate limits, change timestamps). No customer
system has been connected or run through it; that needs a chosen system, a sandbox and the
owner's authorization.

**Exports** (when OpsBridge cannot reach the system): the customer delivers, per
organization, a directory `<OPSBRIDGE_PURCHASING_EXPORT_DIR>/<organization>/` holding the
record files and a `manifest.json` (`opsbridge-export/1`): the producing system, the one moment
the snapshot shows (`extracted_at`, with a time zone), whether it holds every record in scope
(`complete`), and per record its collection, key, PO number, file, content type, SHA-256 and
optionally `modified_at`; withdrawn records are listed separately. Every file is checked
against its digest before use; a file outside the export, a repeated or conflicting identity,
a record modified after `extracted_at` (a mixed snapshot) or an unknown schema refuses the
export. A record is absent only when a complete export does not list it; in a partial export
its absence is unknown and the case goes to review. The data is as old as the export: an
investigation records `extracted_at` as its read time, so the age limit applies to the
export. Tests: `tests/contracts/test_export_source.py` (15, hand-written exports) and
`tests/integration/test_export_investigation.py` (2). No customer export has been read: a
real one needs its own fixtures, captured and sanitized from that system's export, and the
pack mapping for its fields.

## 5. Task connector (follow-up work)

Each tenant's task connection (Tenant settings → Task connection) names the connector, its
destination and a credential reference; add a new connector to `services/connections.py`
(destination shape, validation) and to `workflow/worker.py::connector_for`, which builds it
from the approved destination. Implement `TaskConnector` (`connectors/tasks.py`): `create`, `get` (read-back) and
`find_by_marker`, and declare `capabilities` honestly — idempotency keys, lookup
consistency (strong, eventual or none), whether the provider honours a request deadline
(commits nothing after it: only then can a strong lookup that finds nothing prove an
ambiguous create absent), which HTTP statuses are definite vs ambiguous. If
the provider advertises capabilities, discover them per dispatch and assume the weakest
contract when discovery fails (as `SimTaskConnector` does); a capability the provider does
not actually honour can produce duplicates. Include the operation marker in every created
item. Restrict writes to an allow-listed project and an explicit "writes authorized" setting
(see `connectors/github.py`). Contract-test against a fake from the provider's documentation;
run the live test only with the owner's authorization.

## 6. Tenant, identity and access

Provision the organization's tenant with `tenant-provision --spec FILE` (template
`fixtures/pilot/tenant.example.yaml`, code `backend/src/opsbridge/provision.py`). Never add it
to the demo seed fixture: demo tenants are flagged synthetic, and their accounts share a
password.

The spec gives:
- the slug, tier, pack and model mode;
- the policy files, each validated for the pack and published as an immutable version;
- the identity provider's issuer and the first administrators' subjects.

It creates only that, and the first task connection, in one audited transaction.
Re-running it publishes policy versions added to the spec, and changes nothing else.
The administrators invite everyone else from the app's settings, with roles and approval
scopes.

Connect the customer's OIDC provider (issuer, client, redirect URIs). OpsBridge derives
tenant and roles from its own membership records, never from token claims or headers.

## 7. Prove it before go-live

- `make verify` and `make eval-canary` stay green (core unchanged).
- Their validation set through `eval-rules`; fix mappings/policy, not labels.
- Freeze and run a held-out set (`eval-freeze`, `eval-bench`) with their labels.
- Run the demo script against their pack in a non-production environment.
- Follow docs/pilot-plan.md for anything involving real users.
