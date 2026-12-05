# OpsBridge status

Last updated 2026-12-05. `main` is at `a142b09`, PR #60's merge of 5 December (a revision's
records paired by identifier), and its push run (47495026576) passed every job. Before it, PR
#66 (`3d81c37`, 4 December) added the `har-pdf-v2` supplier invoice layout. Earlier, PR #58
(`1108dc3`, 1 December UTC) pinned the fix for a new HIGH advisory in zlib, CVE-2026-85091,
which had failed the image gate on PR #55's merge (`d3af9ff`) and PR #57's (`a8bd503`) on
30 November.

This page says what is true now. The journal of how it got here, 14 October to 5 November, is
[docs/status-history.md](status-history.md); findings, evidence and blockers per review are in
[docs/production-readiness.md](production-readiness.md).

## Validation levels

| Level | State |
|---|---|
| Local | Built and verified on macOS: unit 955 passed (5 Linux-only skipped, and the live tests), integration 333 on real PostgreSQL, Keycloak and MCP, canary 64/64, 34 receipts verify, every recorded run replays case by case |
| Hosted CI | Passing on `main` at `a142b09` (run 47495026576; PR #60). On `d3af9ff` and `a8bd503`, 30 November, every job passed but the image gate, on a new zlib advisory that PR #58 (`1108dc3`) pins the fix for, as on 28 November before PR #56's pins. CI also runs what this host cannot: the image build and scan, the parser sandbox (Landlock and seccomp), OCR, and the browser tests |
| Real model | Not evaluated: no credential, budget or labellers; the deterministic mock only |
| Task tracker | Contract-tested against a fake of GitHub's API; no live write |
| Purchasing source | The simulator and hand-written exports only; no customer system or export has been read |
| Receiving and disposition | Implemented and tested on synthetic data (rules `opsbridge-rules/1.4.0`, docs/receiving-disposition.md): delivered, accepted and rejected kept apart; late rejections, returns, replacements and credits; a stale approval refused at both write boundaries. No organization's receiving data read; no reviewer has judged the questions or owners; no shipped policy names a disposition owner (a labelled synthetic version does, for tests only) |
| Supplier invoice layouts | Two in the furniture pack: Acme's, and Harbor's `har-pdf-v2` (PR #66, docs/pilot/supplier-format.md). On 16 fresh synthetic cases labelled before its mapping: correct next step 16/16, against 6/16 on `main`'s code. No real supplier's invoice has been read |
| Staging | Not provisioned. The runtime depends on a parser-sandbox check on AWS (docs/deployment.md) |
| Pilot | Not started. Prepared and checked on synthetic data: protocol `opsbridge-pilot/2`, a per-case export check, and a rules-only dry run with outbound writes disabled (docs/pilot/quickstart.md). The external first pass is blocked: no authorized export, reviewer or authorization |
| Release | None published. `release_check.py versions`, `describe` and `ci` pass on `a142b09` (PR #60), checked in a clean worktree of it on 5 December, as they did on `3d81c37` (PR #66) on 4 December, `891a2ff` (PR #59) on 3 December and `1108dc3` (PR #58) on 1 December (UTC). `6829afa`, which passed them on 28 November, no longer qualifies: a release built from it fails the vulnerability scan on CVE-2026-85091 (zlib), as one from `53da540` fails on the 28 November advisories. The tag `v0.1.0-alpha.1` goes on `a142b09`; pushing it is the owner's |

## Open work in the repository

- **PR #36** (the review of 5 November, N01–N08), **PR #37** (name lookups within the
  outbound deadline; proposal status changes and attempt leases on the database's clock) and
  **PR #38** (the approval-wait and execution-time metrics measured between two database
  times; the clock claims corrected) are merged, and so is **PR #39** (the image on Python
  3.12.16 without the OpenSSL and `apt` pins; action updates held 14 days) and **PR #45**
  (OpenTelemetry's API, SDK and OTLP exporter raised together to 1.45.2).
- **Merged on 22 November:**
  - **PR #47**, the pilot's preparation (a rules-only dry run with outbound writes disabled,
    a per-case preflight, scenarios A and B);
  - **PR #48**, receiving and disposition (migration 0025, rules 1.4.0, workflow 1.5.0, the
    Receiving tab);
  - **PR #49**, the source check at dispatch;
  - **PR #50**, Dependabot's Node 26 for the UI build stage.
- **Merged on 28 November:**
  - **PR #53** (a unit test's timing) as `623b928`: the size test had run with the 0.3 s
    time limit meant for the time tests, so a slow runner got 408 before 413;
  - **Dependabot's #54** (15 Python updates; it replaced #42) as `9558cd2`;
  - **PR #56** as `d6bebd5`: the runtime image pins linux-pam and zstd to Debian's fixes
    for CVE-2025-6020 and CVE-2026-124851, both HIGH, which the base image does not carry
    yet;
  - **PR #52** (pilot tenant provisioning) as `6829afa`: `tenant-provision` creates one
    organization's tenant, never a demo tenant, from a spec file, in one audited
    transaction.
- **Merged on 30 November:**
  - **PR #55** (receiving events through Records MCP) as `d3af9ff`: `records/2` adds
    `get_receiving_events`, and receipt lines carry their reason and a count of the PO's
    later events;
  - **PR #57** (what changed since approval, and why nothing was sent) as `a8bd503`: an
    operation refused before dispatch keeps its reasons (`refusal_reasons`, migration 0026),
    and "since approval" lists revisions with the values that differ, and corrections.
- **Merged on 1 December (UTC):** **PR #58** as `1108dc3`: a new HIGH advisory,
  CVE-2026-85091 (zlib), had failed the image gate on every new run since 30 November. The
  base carries no fix yet, so the runtime image pins `zlib1g` to Debian's, beside #56's pins.
- **Merged on 3 December:** **PR #59** as `891a2ff`: the pilot quickstart re-checked from a
  clean clone of `main`; the dry-run test covers all five rehearsal cases; the records of
  #55, #57 and #58.
- **Merged on 4 December:** **PR #66** as `3d81c37`: the `har-pdf-v2` supplier invoice
  layout. Five small mapper features; frozen replays read with the layouts of their
  freeze; fresh cases, errata, a demo export and its browser check
  (docs/pilot/supplier-format.md).
- **Merged on 5 December:** **PR #60** as `a142b09`: since approval, a revision's records are
  paired by the identifiers the document gives them, not by position.
- **PR #67**: these records.
- **Dependabot:** #61 (the UI build stage's Node image), #62 (npm minor and patch; it
  replaced #51), #63 (Python minor and patch), #64 (pypdf 6.21.4 to 7.2.0, a major
  version), #65 (types-pyyaml), #43 (actions), and the older frontend majors #12, #10 and
  #9. The ruleset requires a branch up to date before it merges ("Update
  branch").

## Blockers (each affects only the work that depends on it)

| Needs | Blocks |
|---|---|
| An authorized purchasing export or system, an AP or procurement reviewer, and a frozen cohort | The single-source pilot (A08, A14; docs/pilot-plan.md) |
| A cloud account, a spend ceiling and an identity provider | Staging (A11), whose first step is one task running `opsbridge parser-sandbox-check` |
| A model credential, a budget and independent labellers | Evaluation v2 (A09, A10; docs/evaluation-plan-v2.md) |
| Operator sessions | Usability and effort measures (A14) |
| Decisions on deprovisioning | The account lifecycle (A16; docs/account-lifecycle.md lists six) |
| Authorization to push `v0.1.0-alpha.1`, and to apply the release-tag rulesets | The first release (A12) |
| A GitHub sandbox repository, a token and authorization for writes | A live task-tracker run |

## Known limitations

- A name lookup that never answers no longer delays a request, but keeps its thread until the
  system resolver gives up (16 at most). The offline egress guard covers Python sockets, not
  native code (libpq).
- Rate limits are shared across API instances but are no DDoS defence; the edge's own body and
  time limits are set at staging.
- PDF and e-mail extraction rely on pack-specific patterns: unseen layouts go to review. The
  furniture pack reads two invoice layouts (Acme's, and Harbor's `har-pdf-v2` since PR #66),
  each on synthetic documents from one generator only. OCR was measured on one clean raster
  only. Retrieval is lexical full-text search.
- Uploads are not malware-scanned. Nothing deletes or anonymizes a profile, and there is no
  legal hold. Backups and object versions outlive retention until they expire.
- The benchmark's labels were written by the same agent that wrote the rules, and its responses
  are mocked: it is engineering evidence, not an accuracy claim.
- The v1 recordings depend on their run order: under the workflow versions they were made
  with (1.1.0, 1.2.0), a document's read problems were listed only on its first read in a run.
  New runs (`investigation/1.3.0` and later) list the stored reason on every read; the
  recordings keep their versions and order, and an out-of-order replay fails closed.
- Evidence that changes after approval stops the dispatch. Since PR #57, the Receiving tab
  lists what changed since each approval: documents added or no longer current, revisions
  with the values that differ, and corrections. A revision's records are paired by the
  identifiers the document gives them (line numbers, a receipt row's PO line, an event's ID),
  so an inserted line is the only change listed. A document that renumbers its lines is read
  as it says. Operations refused before migration 0026 keep their reasons only in the audit
  log.
- A pilot tenant is provisioned with `tenant-provision` from a spec file. It has been run only
  against the local database and synthetic specs, never against an organization's identity
  provider.
- Receiving: any evidence change, material or not, makes an approval stale. (A rejection
  only in the purchasing system now stops the dispatch: the executor asks the source first.
  With an export it cannot, so external writes stay in review.) No
  policy names a disposition owner or a hold scope, so the demo tenant sends rejected goods
  to manual review. Only the furniture pack maps receiving events. Records MCP returns them
  since `records/2`, but the explanation model is given only its search tool
  (docs/receiving-disposition.md, sections 10 and 11).
- The S3 store is tested against SeaweedFS only, and alerts reach a local sink only.
- Processes need synchronized clocks. Each comparison takes both its times from one clock: the
  database's for recorded events, leases, the pilot cut-off and the duration metrics; the
  application's for the expiry times it sets (docs/security-and-threat-model.md, T45).

## Next executable task

1. Owner: merge PR #67. Push `v0.1.0-alpha.1` on `a142b09`, where the release checks pass
   (`release_check.py`); not on `6829afa`, whose image now fails the scan. Then the Dependabot
   PRs, each after "Update branch".
2. Owner: the pilot's inputs above: an authorized, sanitized export, one AP or procurement
   reviewer and written authorization. Then follow docs/pilot/quickstart.md, section 6
   (pre-registration first).
3. Owner: a cloud account. Then run `parser-sandbox-check` in one Fargate task first.
4. Owner, for receiving: who resolves rejected goods with the supplier (a `disposition`
   route) and whether a disputed quantity holds the whole invoice or only the disputed
   portion. Each is published as a new policy version; until then the split is shown and the
   payment recommendation left unresolved.
5. Owner: decide two receiving rules changes that the `har-pdf-v2` cases (PR #66) found,
   each a new rules version: ask for evidence that promised replacements were received or
   accepted, and give a disputed rejection its own record (docs/pilot/supplier-format.md,
   section 7).
6. Locally, while waiting: nothing in the brief can advance without these inputs except
   preparation already done. New findings get a regression test first, as before.

## Recent entries

### 2026-12-05: PR #60 merged; the release qualifies on `a142b09` (PR #67)
- PR #60 merged as `a142b09`. `main`'s push run on it (47495026576) passed all four jobs on
  the first attempt, and `release_check.py versions`, `describe` and `ci` pass there,
  checked in a clean worktree of it. #60 changed code the image copies (revision pairing,
  the receiving service and the Receiving panel); that run built and scanned the image
  again. The tag goes on `a142b09`.

### 2026-12-04: PR #66 merged; the release qualifies on `3d81c37`
- PR #66 merged as `3d81c37`. `main`'s push run on it (47359724719) passed all four jobs on
  the first attempt, and `release_check.py versions`, `describe` and `ci` pass there, checked
  in a clean worktree of it. Unlike #59, #66 changed code the image copies (the mapper and
  the furniture pack); that run built and scanned the image again. The tag goes on `3d81c37`.
- PR #60 has `main` merged in. The two PRs conflicted only in these records. On the merge:
  unit 955, integration 333, frontend 18, the canary 64/64 with no change, and every frozen
  recording reproduces case by case (held-out 36/40, security 7/7).

### 2026-12-03: a second supplier invoice layout, `har-pdf-v2` (PR #66)
- The four held-out misses of 15 October were one unmapped layout. On `main`'s code its
  invoices still parse but yield no field (`opsbridge.cli invoice-chain`).
- The furniture pack reads it now. The mapper gained further layouts per PDF source, an
  unlabelled value under a title, `must_match`, refusal of disagreeing header lines, and line
  tables in which every row must read. The matching rules are unchanged.
- On 16 fresh synthetic cases labelled before the mapping existed, through export, preflight
  and case: fields 147/147 (15/147 on `main`'s code), correct next step 16/16 (6/16), and the 5
  invoices that must stop all stop and name the line. Five deviations from the labels are
  listed as errata: 3 label errors, and 2 gaps in rules 1.4.0's disposition questions.
- Frozen plans read with the layouts onboarded by their freeze date. Without that, the
  held-out replay fails closed on fur-heldout-218. With it, every recording reproduces (36/40)
  and the canary is unchanged (64/64).
- The demo ran from a clean worktree with outbound writes disabled, and its browser check
  passed 5 of 5.

### 2026-12-03: PR #59 merged; a revision's records paired by name (PR #60)
- PR #59 merged as `891a2ff`. `main`'s push run on it (47077610580) passed all four jobs, and
  `release_check.py versions`, `describe` and `ci` pass there, checked in a clean worktree of
  it. #59 changed only documentation and a test, none of which the image copies. The tag
  goes on `891a2ff`.
- PR #60: "since approval" paired a revision's records by their position in the document,
  so one inserted line listed every later line as changed: 9 values for a return row above
  the approved receipt row, 13 for an invoice line printed between two others, 14 for an
  event added on top. Records now pair by the identifiers the document gives them (a line
  number, a receipt row's PO line, an event's ID), identical rows of one name first, and
  each value is listed under the record's name. In each of those cases only the added
  record is listed. A document that renumbers its lines is read as it says, and a supplier
  message's claims still pair in order (docs/receiving-disposition.md, sections 7 and 11).

### 2026-11-30: PRs #55, #57 and #58 merged; a zlib advisory and its pin; the dry run re-checked (PR #59)
- PR #55 merged as `d3af9ff` and PR #57 as `a8bd503`. `main`'s runs on both passed every job
  but the image gate: Trivy found CVE-2026-85091 (zlib, HIGH, fixed in
  1:1.2.13.dfsg-1+deb12u1) in the base image, whose newest build (24 November) has the old
  version. #55's and #57's heads had passed the scan on 29 November. A release built from
  `6829afa` would fail the same scan, so that commit no longer qualifies.
- PR #58 pins `zlib1g`. It merged as `1108dc3` on 1 December (UTC). `main`'s push run on it
  (46566480945) passed all four jobs on the first attempt, and `release_check.py versions`,
  `describe` and `ci` pass there, checked in a clean worktree of it. The tag goes on
  `1108dc3`.
- The pilot quickstart, walked from a clean clone of `main` at `a8bd503` with the local demo
  database: every step's output was as written, including the five cases in Chromium, INV-8401's
  Receiving tab, and a refused follow-up with 0 tasks in the simulator. The 17 November
  approvals, refused before migration 0026, read their reason from the audit log. The
  quickstart now says what the refused follow-up shows.
- The dry-run integration test covers all five rehearsal cases (two before): outcome, reason
  codes, next step and the quoted sentences, and the refused follow-up's reasons.

### 2026-11-29: what changed since approval, and why nothing was sent (PR #57, after #55)
- Before, on the stack, with a follow-up approved and its dispatch held:
  - **a correction** (receipt quantity 20 → 18): the dispatch was refused, but "since
    approval" listed no change and required "nothing";
  - **an expired approval:** refused, and "since approval" required "nothing";
  - **a re-issued receipt:** listed as two unrelated changes, with no values.
- Now:
  - `operations.refusal_reasons` (migration 0026) keeps what the write boundary found, and
    the operations API and the Proposals tab show it;
  - "since approval" lists a revision as one change with the values that differ, and a
    correction with its before and after values and reason;
  - a refused write with unchanged evidence says why nothing was sent.
- One phrasing for refusals (`refusal_summary`); the source check's audit detail is
  unchanged word for word.
- Three tests failed before the change. With them and the migration test: unit 928,
  integration 330, frontend 18. `alembic check` finds no drift, and every recording replays
  case by case.

### 2026-11-28: PRs #53, #54, #56 and #52 merged; the image gate passes again
- PR #53 merged as `623b928`, Dependabot's #54 as `9558cd2`, PR #56 as `d6bebd5` and PR #52
  as `6829afa`.
- `main`'s push runs on `623b928` (46121914396) and `9558cd2` (46128947786) failed only the
  image gate: Trivy found CVE-2025-6020 (linux-pam) and CVE-2026-124851 (zstd), both HIGH,
  in the base image. #56 pins the fixed packages. The runs on `d6bebd5` (46220326730) and
  `6829afa` (46220354912) passed every job.
- On `6829afa`, `release_check.py versions`, `describe` and `ci` pass, checked in a clean
  worktree of it. `53da540` no longer qualifies: a release built from it would fail the same
  scan.
- PR #55 merged `main` in (`ece5213`). With #53's test, unit is 928.

### 2026-11-28: receiving events through Records MCP (PR #55, after #52)
- Before: `get_receipt_lines` returned what was posted on a receipt and nothing recorded
  after it. A receipt posted as 20 accepted and rejected by 2 later read as 20 accepted, and
  no Records tool listed the event.
- `records/2` (`mcp_services/records.py`):
  - **`get_receiving_events(po_number)`** returns the PO's current events with citations,
    the source's `occurred` and OpsBridge's `recorded_at`.
  - **`get_receipt_lines`** adds each line's rejection reason and `receiving_event_count`.
  - **Scope:** only records whose document an investigation of the delegated case has read,
    as for every Records tool.
- **Not changed:**
  - **The explanation model's tools:** still only `search_case_evidence`. It reads the
    evidence the findings cite, which includes the events they applied.
  - **The recordings:** the cassettes record only that search, and every one still replays
    case by case.
- docs/receiving-disposition.md, section 10, had said the cassettes bind the receipt-lines
  output; it now says what they record.
- Test: `test_a_later_rejection_reaches_records_mcp_once_the_case_has_read_it`. It and the
  discovery test fail without the change ("Unknown tool").
- Unit 927, integration 326, `make eval-replay-check` reproduces every recording.

### 2026-11-23: PRs #47 to #50 merged; a timing flake on `main` (PR #53)
- PRs #47, #48 and #49 merged on 22 November as `eef3ab1`, `bd36c7a` and `8aef184`, and
  Dependabot's #50 as `53da540`. `main`'s push CI passed on each, except `8aef184`.
- On `8aef184` one unit test failed:
  `test_a_body_over_the_limit_is_refused_as_soon_as_it_passes_it[chunked]` got 408 instead
  of 413.
  - Cause: every test in the file used the 0.3 s time limit meant for the time tests, and a
    slow runner took longer than that to send the 21 chunks.
  - PR #53 gives the size tests 30 s. Its new test sends the same body slowly and expects
    413; with the old default it fails with 408, as on CI. No product code changed.
- On `53da540`, run 45127820253 passed all four jobs on the first attempt, and
  `release_check.py versions`, `describe` and `ci` pass, checked in a clean worktree of it.

### 2026-11-19: pilot tenant provisioning (PR #52, after #49)
- Before: only the synthetic demo tenants could be created (`seed-demo`), and their accounts
  share one password. The quickstart left a pilot tenant to the owner, with no command.
- `tenant-provision --spec FILE [--dry-run]` (`provision.py`, template
  `fixtures/pilot/tenant.example.yaml`) creates one organization's tenant in one audited
  transaction:
  - the tenant, not flagged as a demo;
  - settings, rules only by default;
  - the first task connection;
  - its policy versions, validated for the pack;
  - its first administrators, by identity-provider subject.
- Everyone else joins by invitation in the app. A re-run publishes added policy versions and
  changes nothing else.
- Refused, with nothing written: a demo slug or tenant, a demo account's subject, another
  pack, a policy for another pack, a changed policy under the same version, a model mode the
  tier lacks, and unfilled template values.
- Tests: 23 unit (the spec), 7 on the stack:
  - what is written and audited;
  - the administrator invites through the app, and a demo administrator has no access;
  - re-runs, atomic refusals and dry runs;
  - `seed-demo` leaves the tenant alone.
  - A mutation flagging the tenant as a demo fails 5 of them.
- Unit 927 (frontend 17), integration 325.

### 2026-11-18: source freshness at dispatch (PR #49, draft, after #48)
- Reproduced on #48's head: a follow-up approved on 20 accepted was sent after a rejection of
  2 was recorded in the purchasing system only (case not re-run). Local freshness could not
  see it, and the 24-hour window was open.
- Before every new external write the executor now asks the purchasing system whether it
  still holds what the approval rests on (`workflow/source_check.py`). Changed: the operation
  is `source_changed`. Cannot tell (an export, an outage, an incomplete listing): it is
  `source_unverified`. Either way the connector is never called and the proposal is
  superseded.
- Tests: 6 on the stack, 14 unit. The regression test fails with the check switched off.
  Unit 904 (frontend 17), integration 318, canary 64/64, every recording replays.
- Exports cannot establish freshness, so with an export follow-up tasks stay in review (the
  pilot keeps outbound writes disabled anyway).

### 2026-11-18: receiving and disposition (PR #48, draft, after #47)
- Baseline on `344225d`: a short delivery and a rejection with the same 18 accepted asked
  receiving the same question. A rejection recorded after the receipt was ignored (the case
  matched). A return of rejected units subtracted them twice. The rejection reason was
  dropped, and a receipt with no status was read as accepted. 26 new rule tests failed
  there; the 4 controls passed.
- Rules `opsbridge-rules/1.4.0`, workflow `investigation/1.5.0`, migration 0025
  (`receiving_events`, `receipt_lines.reason`): receiving events with their own occurrence
  time; disposition questions with an owner from policy, or a statement that none is set;
  the matched and disputed split, with no amount and no payment action.
- After approval: a late rejection stops the pending follow-up at the worker and the casework
  tool; an identical reimport keeps the approval. After execution the action is kept, an audit
  event records the change, and the Receiving tab asks for reconciliation.
- Every frozen recording replays case by case. The canary changed only its rules version and
  a `hold_unconfigured` note on 18 cases. The rehearsal's scenario A was relabelled
  (inspection record), with the reason in the fixture.
- Unit 885 (frontend 17), integration 311, canary 64/64, 33 receipts verify, every recording
  replays case by case. The two 18-unit cases and the late-rejection demo were walked in a
  browser against `make dev`.

### 2026-11-17: pilot preparation (PR #47, draft)
- Scenario A: 20 billed, 18 accepted, 2 rejected, and the supplier says all 20 arrived. The
  finding said "only 18 were received", cited no rejected row, and called the supplier's
  statement a conflict. Rules `opsbridge-rules/1.3.0` count and cite the rejected units
  and note that the claim agrees with receiving. New runs use `investigation/1.4.0`;
  recorded runs keep rules 1.2.0 and replay case by case.
- Scenario B passes on the existing checks: a follow-up approved on 8 of 10 is not sent
  once a corrected receipt is read, and the case returns for review.
- `OPSBRIDGE_OUTBOUND_WRITES=disabled` refuses writes outside OpsBridge in the worker and
  Casework MCP, with its own category so approvals stand. `/readyz` reports it.
- `export-check` says per invoice whether a case can be evaluated reliably;
  `pilot-rehearsal-export` writes five synthetic cases as an export.
- 36/40: both modes missed the same four held-out cases in every repeat; no discordant case
  (`scripts/bench_pairing.py`).
- Unit 770, integration 295, canary 64/64, replay check reproduces every recording; the
  quickstart passed from a clean clone, with a browser walk-through.

### 2026-11-17: PR #45 merged and qualified
- PR #45 merged as `53e6c5a`. Its push CI run on `main`, 44078427478, passed all four jobs on
  the first attempt, and `release_check.py versions` and `ci` pass on that SHA (checked in a
  clean worktree of it). README, this page and the readiness record name it.

### 2026-11-16: PR #39 merged; OpenTelemetry raised by hand (PR #45)
- PR #39 merged on 8 November as `2cd06dc`. `main`'s CI failed there: GitHub answered 504 to
  the SBOM step's download of Syft's checksums, after every test had passed. The failed job
  was re-run and passed (42468377115, attempt 2); `release_check.py versions` and `ci` pass
  on `2cd06dc`. Just after the re-run, `ci` still failed, because the Actions API's `status`
  filter showed the run in progress; about four minutes later it passed. That was lag, so
  nothing changed.
- Dependabot's weekly `uv` update failed on OpenTelemetry's API, SDK and OTLP exporter, which
  pin one another's version. All three were raised together to 1.45.2; only the eight
  OpenTelemetry packages change in the lock. ADR 0002 says to raise them together by hand.
- Unit 754 passed, integration 288. The first integration run after the Podman VM booted had
  one failure (`test_machine_identity_token_is_audience_scoped`); its message was not kept.
  It passed alone, in a second full run, and straight after a cold Keycloak restart.

### 2026-11-07: PR #38 merged; the Python 3.12.16 base; actions held two weeks (PR #39)
- PR #38 merged as `4615569`; `main`'s CI passed on it (42356139646), and `release_check.py
  versions` and `ci` pass on it. README, this page and the readiness record name it.
- Dependabot #31 checked by reading each base image's package database from the registry.
  The tag's build of 5 November carries OpenSSL 3.0.22-1~deb12u2 and `apt` 2.6.2; #31's build
  of 28 October still had `apt` 2.6.1. The image now uses the newer build without the two
  pins, and the alert sink, ADR 0002 and the deployment guide name 3.12.16. The image job
  passed on it, the HIGH gate included (42358423116).
- Dependabot waited only its default 3 days before proposing an action (#33: `setup-uv`,
  ten days old). Its action updates now wait 14 days, the record's rule; the new test in
  `tests/test_workflows.py` failed first.
- Unit 754 passed.

### 2026-11-07: PR #37 merged; durations and clock claims (PR #38)
- PR #37 merged as `ff24e06`; `main`'s CI passed on it (42340729942), and `release_check.py
  versions` and `ci` pass on it. README, this page and the readiness record name it.
- The approval-wait and execution-time metrics subtracted a database time from the
  application's clock: about 300 s with it 5 minutes ahead, 0 with it behind. They subtract
  two database times now (`tests/integration/test_observability.py`).
- #37's threat-model entry T45 said every row is dated by the database; many are dated by the
  application. Corrected after checking each comparison: each takes both its times from one
  clock, and the session prune, which mixes them, waits 24 hours by default.
- Unit 753 passed, integration 288.

### 2026-11-06: PR #36 merged; lookups and recorded times (PR #37)
- PR #36 merged as `e0f1e2d`; `main`'s CI passed on it (42336948253), and `release_check.py
  versions` and `ci` pass on it. README, this page and the readiness record name it.
- The outbound deadline now covers the name lookup and each address tried. Before, a lookup
  that answered after 3 s held a 0.5 s request for 3 s, and three unanswered addresses took
  1.6 s against 0.6 s.
- A proposal's status changes were dated by the application's clock, every other recorded time
  by the database's: the pilot cut-off test failed by chance with the database 0.2 s ahead,
  and every time with the application 5 minutes off either way. The in-flight check for
  another worker's attempt mixed the two clocks too: an hour ahead, a worker reconciled and
  dispatched instead of backing off. Both use the database's clock now; the back-off had no
  test before.
- Unit 753 passed, integration 286, canary 64/64, receipts and replays as before.

### 2026-11-06: evaluation v2's labelling prepared before any label (A10)
- `opsbridge eval-labels` reads labels and adjudications strictly. It reports Cohen's kappa
  per field and labeller pair, keeps every disagreement with every label, and builds the
  reference only from independent, reasoned adjudications. The reference is incomplete while a
  dispute remains (exit 1).
- Tested against kappas worked out by hand (`tests/evaluation/test_labeling.py`); dropping
  the chance correction fails two tests. No labeller or label exists.
- docs/developer-commands.md still described `pilot-report` under protocol `/1` (missed in the
  N05 docs). It now names `/2`, `--cohort`, the required `--as-of` and the exit codes.

### 2026-11-06: the run-order defect fixed for new runs (`investigation/1.3.0`)
- Reproduced first: two investigations of an unreadable invoice with unchanged bytes listed
  different uncertainty; the second had lost the invoice's reason. Under 1.3.0 a record's
  problems are the reason stored with the version read, the same for new and unchanged
  bytes; a rejected parse's reason is now listed too.
- 1.1.0 and 1.2.0 stay so the v1 and v1-rerun recordings replay with the versions they pin;
  the replay check still reproduces every recorded run, and the canary is 64/64.
- Unit 735 passed (5 skipped), integration 282 passed.

### 2026-11-06: the status split; the sandbox runtime
- The journal moved to docs/status-history.md unchanged, and this page was rewritten to the
  present (review G: status drift).
- The staging runtime for the parser sandbox was checked against AWS's documentation; nothing
  ran on AWS. Fargate publishes no kernel or security-module details, so one task running
  `parser-sandbox-check` decides. If it fails, use ECS on EC2 with Amazon Linux 2023 on kernel
  6.12 or 6.18: Landlock is enabled in those builds from August 2025, while 6.1 lacks the TCP
  rules. `best_effort` is an owner's decision, never a fallback (docs/deployment.md).
