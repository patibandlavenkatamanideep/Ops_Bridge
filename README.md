# Ops_Bridge
AI procurement exception investigation with evidence-backed findings, human-approved actions, reliable tool execution, and verifiable evaluation receipts

OpsBridge helps an accounts-payable or procurement investigator work out why an invoice is
blocked — a missing goods receipt, a quantity mismatch or a price mismatch — and take the
correct, evidenced next step. It reads the purchase order, receipts, invoice and supplier
messages, matches them with deterministic rules, cites every finding to the exact document
line, optionally lets a model explain and draft (never decide), and executes a follow-up
only after a different person approves the exact version they reviewed.

> All data in this repository and in the screenshots is synthetic. OpsBridge has not been
> used with real customer data, deployed to a cloud, or validated with a real model or by
> operators. See "Status" below before drawing conclusions.

| Case queue | Investigation with cited findings |
|---|---|
| ![Case queue](docs/images/01-case-queue.png) | ![Investigation](docs/images/02-investigation.png) |
| **Evidence: cited line highlighted beside extracted fields** | **Proposal bound to version, digest, policy and expiry** |
| ![Evidence](docs/images/03-evidence.png) | ![Proposal and execution](docs/images/04-proposals-execution.png) |
| **Benchmark runs with intervals and receipts** | **Tenant settings: tier gates features, not authority** |
| ![Evaluation](docs/images/05-evaluation.png) | ![Tenant settings](docs/images/07-tenant-settings.png) |
| **Operations dashboard (Grafana, local profile)** | |
| ![Grafana overview](docs/images/08-grafana-overview.png) | |

## What it does

- **Deterministic matching** with Decimal money, units and conversions, effective-dated
  policies, cumulative receipts net of returns and prior allocations; anything it cannot
  evaluate exactly becomes an explicit manual-review or needs-information finding.
- **Receiving and disposition**: delivered, accepted and rejected kept apart; late
  rejections, returns, replacements and credits as dated, cited events; the next question
  goes to receiving or the policy's disposition owner, and a stale approval is refused
  ([docs/receiving-disposition.md](docs/receiving-disposition.md)).
- **Evidence and citations** to page/line, CSV row or JSON pointer of a specific document
  version and digest; corrections overlay the original extraction, never replace it.
- **Bounded agent steps** (mock, Anthropic or local Ollama behind one contract): read-only
  evidence search through an MCP service; validators reject unsupported numbers, unknown
  citations, prohibited claims and any route that differs from the rules.
- **Approval and execution**: immutable proposals with canonical payload digests;
  approvals bound to version, policy, sources and expiry with separation of duties;
  transactional outbox; attempt ledger; read-back confirmation; reconciliation by declared
  connector capability; `outcome_unknown` for human review instead of blind retries. Before
  a follow-up task is sent, the purchasing system itself is asked whether it still holds what
  was approved; if it changed or cannot say, nothing is sent and the action returns to review.
- **Isolation and privacy**: OIDC sessions, PostgreSQL row-level security with non-bypass
  roles, tenant-scoped artifacts and retrieval, upload defences, retention and deletion,
  redacted logs and telemetry.
- **Portability**: two purchasing contexts — office furniture (JSON/CSV/PDF) and IT hardware
  (camelCase JSON, local-inference policy) — run through the same core, configured by packs.
- **Evaluation**: frozen benchmark with hand-labelled held-out cases, strict offline replay,
  EvalSeal receipts with tamper detection.

## Status (2026-11-30)

| Level | State |
|---|---|
| Local application | All build phases and the production-review fixes verified locally (unit 928, integration 330, including real Keycloak, PostgreSQL and MCP); browser tests run in hosted CI |
| Production readiness | **Not ready.** The production review listed 18 findings (A01–A18). Done: A01–A05, A07, A13, A17; in part A06, A08, A12 (the `main` ruleset is applied; the release is prepared), A14, A15, A16; the rest need access or decisions. A later review (5 November, N01–N09): N01–N08 fixed and on `main` (PR #36), N09 not defined in its brief. Status and evidence per finding: [docs/production-readiness.md](docs/production-readiness.md) |
| Real model validated | **No** — no credentials or local model; agent path verified with a deterministic mock only |
| External connector validated | **No** — GitHub Issues connector contract-tested against a fake of the documented API; live run needs a sandbox repo, token and authorization |
| Hosted CI | **Passing** on `main` at `6829afa` (run 46220354912; PR #52's merge). On `main`'s head, `a8bd503` (PR #57), and on `d3af9ff` (PR #55), every job passed but the image gate, which a new zlib advisory fails until PR #58. CI is required by `main`'s ruleset before a pull request merges: lint, types, unit, canary, receipts, build; integration; browser; image build, smoke test, evidence bundle round trip, SBOM and vulnerability scan |
| Release | **Not published** — the first, explicitly experimental tag `v0.1.0-alpha.1` qualifies on `main`'s head, `6829afa`, as it stood before PRs #55 and #57, by `release_check.py`, but since 30 November that image fails the release's vulnerability scan on a new zlib advisory; PR #58 pins the fix, and the tag goes on a head that carries it. The release also builds, verifies and attests the evidence bundle; the owner pushes the tag |
| Staging deployed | **No** — AWS plan in docs/deployment.md, not provisioned |
| Receiving and disposition | Implemented and tested on synthetic data only (rules `opsbridge-rules/1.4.0`); no organization's receiving data or reviewer yet |
| Operator pilot measured | **No** — protocol, measures (`pilot-report`), a per-case export check, a rules-only dry run with outbound writes disabled and the pilot tenant's provisioning (`tenant-provision`) are ready and checked on synthetic data ([docs/pilot/quickstart.md](docs/pilot/quickstart.md)); no export, reviewer or authorization yet |

Held-out benchmark (40 synthetic cases, mocked responses): correct next action 36/40 = 0.90
(Wilson 95% 0.77–0.96) for both rules-only and agent-assisted modes; all four misses are an
unseen supplier invoice layout, escalated safely to a person. This is engineering
verification on synthetic data, not evidence of real-world accuracy or time savings —
details and limits in [docs/evaluation-results.md](docs/evaluation-results.md).

## Quickstart (macOS or Linux with Docker or Podman)

Prerequisites: Python 3.12 via [uv](https://docs.astral.sh/uv/) 0.10, Node 24+, Docker or a
Podman machine, GNU Make. No paid API keys are needed.

```bash
make doctor          # checks prerequisites without printing secrets
make setup           # locked dependencies; creates .env with generated local secrets
make infra-up        # PostgreSQL 16 (:5433), Keycloak (:8081), S3-compatible test store (:8333)
make migrate
make seed-demo       # only the two synthetic demo tenants
make dev             # loads the synthetic dev records into the simulator, then API :8000,
                     # worker, MCP services, simulator, UI http://localhost:5173
```

Sign in with a demo user (`furn-investigator`, `furn-approver`, `furn-admin`,
`it-investigator`, …; password `OPSBRIDGE_DEMO_USER_PASSWORD` in your `.env`). Or run
everything in containers: `make demo-containers` (UI on http://localhost:8000).

Checks: `make verify` (lint, types, unit, canary, receipts, migrations, alert rules,
integration, browser, build), `make eval-offline` (strict offline benchmark replay, seals receipts), `make eval-replay-check` (the same comparison, seals nothing),
`make restore-drill`. Command reference: [docs/developer-commands.md](docs/developer-commands.md).
Demo walkthrough: [docs/demo-script.md](docs/demo-script.md).

## Limitations

- Synthetic data only; 104 benchmark cases (target ~120), labelled by the same author that
  wrote the rules.
- Supplier PDF layouts outside the pack mappings are escalated, not read. Scanned invoices
  go to a person; optional local OCR (off by default) shows their text and field values for
  review but never feeds the rules, and has not been tried on a real paper scan. Retrieval is
  lexical, not semantic.
- No real model, live connector, cloud deployment or operator trial has been performed. There is no WAF; application rate limits are not a DDoS defence.
- Not production-ready. No compliance, fraud-detection or cost-saving claims.

## Documentation

[architecture](docs/architecture.md) · [discovery](docs/discovery.md) ·
[data contracts](docs/data-contracts.md) · [receiving and disposition](docs/receiving-disposition.md) ·
[integrations](docs/integrations.md) ·
[agents and models](docs/agents-and-models.md) · [execution and recovery](docs/execution-and-recovery.md) ·
[security and threat model](docs/security-and-threat-model.md) ·
[privacy and retention](docs/privacy-and-retention.md) ·
[evaluation plan](docs/evaluation-plan.md) / [results](docs/evaluation-results.md) ·
[operations](docs/operations.md) · [deployment](docs/deployment.md) ·
[operator guide](docs/operator-guide.md) · [pilot plan](docs/pilot-plan.md) ·
[integration onboarding](docs/integration-onboarding.md) · [case study](docs/case-study.md) ·
[acceptance scenarios](docs/acceptance-scenarios.md) · [final report](docs/final-report.md) · [status](docs/STATUS.md) ·
[production readiness](docs/production-readiness.md) ·
[requirements traceability](docs/requirements-traceability.md)

## License

MIT — see [LICENSE](LICENSE). Third-party dependencies and their licenses:
[docs/adr/0002-dependency-selection.md](docs/adr/0002-dependency-selection.md).
