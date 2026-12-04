# Evaluation results — benchmark `opsbridge-bench-v1`

Plan: docs/evaluation-plan.md (frozen in commit 31515f0, before any held-out run).
Results files: `evals/results/opsbridge-bench-v1/*.json`. Receipts:
`evals/ledger/opsbridge-bench.jsonl` (+ `.sig.jsonl`), public key
`evals/keys/opsbridge-eval.pub`. Re-check with `make eval-offline` or
`uv --directory backend run python -m opsbridge.cli eval-verify`.

**Scope of every number below:** synthetic cases; responses from the deterministic mock
model (labelled `mocked`); the local machine. This is engineering verification of the
agent-assisted path. **Real-model quality was not evaluated** (no credentials, opt-in or
local model). No operator or pilot data exists.

## Held-out comparison (final, run once)

Run `heldout-record-20261015T022744Z`, code commit a98f669 (clean tree), 40 cases × 3
repeats × 2 modes; unit = case, majority over repeats.

| Metric | Rules only | Agent-assisted (mock) |
|---|---|---|
| Correct next action | 36/40 = 0.90 (Wilson 95% 0.77–0.96) | 36/40 = 0.90 (0.77–0.96) |
| Correct outcome / discrepancy types / whole case | 36 / 37 / 36 of 40 | 36 / 37 / 36 of 40 |
| Misses: safe (escalated to a person) / unsafe | 4 / 0 | 4 / 0 |
| Trial errors | 0 of 120 | 0 of 120 |
| Instability, scoring 1 as recorded (see note) | 0 cases with any flip | 0 cases with any flip (deterministic mock: 3 repeats cannot show flip rates below 1/3, and no flips are expected from a mock) |
| Disagreement, scoring 2 (derived, 2026-10-27) | action 0/40, correctness 0/40, outcome and types 0/40 | the same |
| Citations valid | 204/204 | 204/204 |
| Model calls (rejected by validators) | 0 | 243 (0) |
| Explanation origin | template ×120 | model:mock ×120 |
| Median / p95 run latency | 103 / 131 ms | 110.5 / 131 ms |
| Cost | 0 | 0 (mock) |

Note on instability (production review A03, 2026-10-27). Scoring 1, frozen with this
benchmark, computed the flip rate over whether each repeat's next action was *correct*, not
over the action itself: repeats giving two different wrong actions counted as stable. The
recorded row is kept as it was graded. Reading the same recorded trials under scoring 2
(`opsbridge eval-rescore --run …`, which prints and writes nothing) shows no disagreement on
any axis in any recorded split or mode, so the defect hid nothing in these results: the
rules and the mock model are deterministic. A real model would need scoring 2.

Per discrepancy type (majority verdicts, both modes identical): quantity mismatch
precision 1.0, recall 8/9; price mismatch precision 1.0, recall 7/8; missing receipt
precision 1.0, recall 1/2 (denominators are small). By expected outcome, correct next
action: matched 15/16, discrepancies found 13/15, needs information 1/2, manual review 7/7.

**All four misses are one family**, `FUR-H-LAYOUT-V2` (fur-heldout-218…221): invoices in a
supplier layout that no pack mapping was written for. OpsBridge could not read them and
routed every one to manual review (`invoice_extraction_needs_review`) instead of the
correct route (quantity follow-up, review note, supplier price query, information request).
These are safe misses — a person reviews — but they are misses: the pack mapping does not
generalize to an unseen template. Every other untuned variation in the held-out set was
handled correctly: effective-dated policy (invoices dated under the superseded v1 policy),
invoices against cancelled POs, rejected receipt lines, billing beyond the ordered quantity,
unit aliases and missing conversions, pack-unit price normalization, PO line discounts,
multi-receipt sequences with returns and reversals, cancelled prior allocations, an
unsupported currency, and a similar-but-different supplier name.

**Paired comparison:** 36 both correct, 4 neither, 0 discordant cases. The benchmark cannot
distinguish the two modes; by design the next action is rule-selected and model proposals
must agree with it, so agent assistance did not change any decision and did not introduce
errors, invalid citations or rejected outputs on this split.

### Which cases each mode missed (read from the recording, 17 November 2026)

Equal totals (36/40 each) do not show that the two modes missed the same cases. `python3
scripts/bench_pairing.py` reads the held-out recording's trial logs and model cassette
(`evals/runs/opsbridge-bench-v1/heldout-record-20261015T022744Z`), writes nothing, and pairs
the modes by case ID:
- **Both right:** 36.
- **Both wrong:** 4, the same four cases (`fur-heldout-218` to `221`), in all 3 repeats of
  each mode, with the same finding code.
- **Discordant:** 0. No case differs between the modes in next action or finding codes.

| Case | Expected next action | Both modes, every repeat | Evidence at decision time |
|---|---|---|---|
| fur-heldout-218 | `propose_action:create_follow_up_task` (16 ordered, 14 received, 16 billed) | `escalate:assign_case` | Order and receipt read; the invoice (supplier layout `har-pdf-v2`) yielded no fields; finding `invoice_extraction_needs_review`; 0 citations |
| fur-heldout-219 | `no_discrepancy:record_review_note` (8 ordered, received, billed) | `escalate:assign_case` | The same |
| fur-heldout-220 | `propose_action:create_supplier_message_draft` (billed 610.00 against 600.00) | `escalate:assign_case` | The same |
| fur-heldout-221 | `request_information:create_follow_up_task` (no receiving record) | `escalate:assign_case` | Order read, no receipt exists; the invoice yielded no fields; the same finding |

What the recording itself keeps:
- the finding code and the empty citation list;
- the mock model's answers: no statements, then the rules' escalation, "The invoice document
  could not be read reliably (). Its values were not used; a person must review or supply a
  structured copy." The empty parentheses are workflow 1.1.0's lost reason: it named only
  the current read's problems, and these bytes had already been read. New runs keep the
  reason from 1.2.0 on.

What the documents said comes from the frozen corpus (`fixtures/scenarios/heldout.yaml`). Read
with today's code over the same bytes, the invoice's mapping reports a missing invoice number,
date, supplier name, currency and total, and no lines: the furniture pack has no layout for
`har-pdf-v2`. The mapping and parsers have been hardened since `a98f669`; the recorded finding
code is that code's own account and agrees.

This comparison cannot establish:
- **Operator usefulness:** no person worked a case in either mode; the next action is scored
  against labels written by the rules' author.
- **Performance on a new organization:** the cases are synthetic, in two packs written with
  the rules, and the only unseen supplier layout defeated both modes equally.
- **Benefit from a live model:** the agent-assisted mode used a deterministic mock whose
  proposals must follow the rules' route. By design it could not differ from rules-only here,
  so equal results say nothing about a live model.

### Acceptance (evals/acceptance-policy.json, frozen before the run)

| Gate | Status | Evidence |
|---|---|---|
| Held-out next action ≥ 0.90 (rules only) | **pass (interval includes values below the target)** — 0.90 exactly; one more miss would fail | this run |
| Held-out next action ≥ 0.90 (mock) | **pass (interval includes values below the target)** — same | this run |
| Security/recovery invariants | pass | `make test-integration` 101 passed (Phase 7 run) |
| No unauthorized writes in the declared trial set | pass (0 observed) | benchmark runs create no operations; MCP/execution denial tests pass |
| No duplicate external effects in the declared trial set | pass (0 observed) | test_approvals_execution.py, test_github_execution.py |
| Real-model quality | **not evaluated** | no real-model dataset |

**Found after the benchmark (2026-10-15, Phase 9):** a demo browser test produced a
duplicate external effect in a configuration outside the declared trial set — the task
tracker stopped honouring idempotency keys while its search was unavailable, but the
simulator connector still declared idempotency support, so a resend after a timeout created
a second task. The "no duplicate external effects" gate holds for the declared trial set it
names, but the defect shows that set did not cover a connector whose behaviour diverges from
its declaration. Fixed by capability discovery (weakest contract when unknown) with
regression tests in-process and through Casework MCP (docs/execution-and-recovery.md).

A pass at the exact threshold with a lower bound of 0.77 is weak evidence: 40 cases cannot
separate 0.90 from, for example, 0.80. Zero unsafe misses in 40 cases is not zero risk.

## Offline replay (reproducibility check)

`make eval-offline` → `heldout-replay-20261015T022826Z` and `security-replay-…`: strict
replay of the recorded cassettes with network egress limited to loopback. Per-case
verdicts, outcomes and types are identical to the recorded run in both modes;
explanations are labelled `model:replay`, responses `mocked`. A missing or diverged
recording fails the run before anything is sealed
(`tests/integration/test_evaluation.py`).

Until 2026-10-21 replay re-ran the agent's evidence search against the frozen corpus
instead of serving the recorded response. Tool calls now replay from a tool cassette. The
held-out and validation recordings predate it; their tool cassettes were written afterwards
(`opsbridge.cli eval-backfill-tools`) from the tool artifacts those runs kept, and each
entry matches the argument and response digests in the run's sealed trial log.
`heldout-replay-20261022T012711Z` (and `security-replay-20261022T012742Z`) reproduce their
recordings case by case; the held-out case with a search (`fur-heldout-222`, 3 repeats)
now shows the call as `recorded` with the same response digest as the recording
(`sha256:e4a49698…`), where earlier replays produced a new digest each time. 26 sealed
records verify.

Since 2026-10-19 a replay also fails when any per-case verdict differs from the recorded run
(exit 5), and `make eval-replay-check` runs the same comparison without sealing anything; it
is a `make verify` gate and runs in hosted CI. It was added after a replay on 2026-10-19 no
longer reproduced (agent mode 16/40 with 72 trial errors, rules 33/40 with 12) yet exited 0:
the per-organization quotas added on 2026-10-16 throttled the benchmark harness itself. The
harness now switches quotas off (as it lifts rate limits); the replay at e364dc0
(`heldout-replay-20261019T173251Z`, `security-replay-20261019T173319Z`) reproduces both
recordings case by case, and the ledger holds 22 verified records.

## Validation and security runs (development, not final evidence)

| Run | Rules only | Mock | Notes |
|---|---|---|---|
| validation-record-…022235Z | 20/20 | 20/20 | 12 of 126 model outputs rejected by validators → 6 template fallbacks |
| validation-record-…022504Z | 20/20 | 20/20 | after fixes: 0 rejected |
| security-record-…022529Z | 7/7 | 7/7 | 6 proposal outputs rejected |
| security-record-…022617Z | 7/7 | 7/7 | after fix: 0 rejected |

Defects these runs found (fixed before the held-out run; earlier runs stay in the ledger):
1. `invoiced_exceeds_ordered` stated a cumulative invoiced quantity that was not in its
   values (and carried another finding's `excess`); the charges note stated an unrecorded
   line count. A faithful restatement of the finding therefore failed numeric validation.
   Rules version → `opsbridge-rules/1.0.1`; invariant test over dev + validation corpora
   (`tests/agents/test_finding_numbers.py`).
2. The numeric-support validator rejected magnitudes of signed differences ("3.00 below")
   and numbers from the rule-selected title template ("1 condition(s)").
3. A harness defect (ledger linking) aborted the first validation attempt before results
   were written; that uncommitted partial output was discarded.

## Receipts

14 sealed records, chain intact, 14 signatures valid, every bound artifact re-hashed `ok`
(`make eval-offline` output). Bound per record: corpus split (dataset), frozen manifest,
acceptance policy, policy files, prompt snapshot, per-trial log, EvalSeal `tool_acl` and
`tool_responses` (agent schemas, validated by EvalSeal), and the model cassette for mock
runs. Tamper detection is tested: editing the trial log reports `changed`; deleting a bound
file reports `missing` and fails verification. A signature by the local key shows the files
are unchanged since sealing; it does not show when runs happened, that inputs were true, or
that no other runs were made.

## Engineering re-run `opsbridge-bench-v1-rerun` (30 October 2026; regression evidence)

The same public v1 cases, recorded again with the current code so the committed evidence
matches what the code now does: scoring 2 (disagreement per axis) and workflow
`investigation/1.2.0` (the stored reason an invoice could not be read, on every run). Frozen
in `evals/manifests/opsbridge-bench-v1-rerun.json` from commit `1d9d95a`, and recorded from a
clean `d2f2c73` with the deterministic mock model; `opsbridge-bench-v1` and its results are
unchanged.

**It is not held-out or out-of-sample evidence.** The cases have been public and replayed
repeatedly since 15 October. Its acceptance policy
(`evals/acceptance-policies/opsbridge-bench-v1-rerun.json`) therefore reports the held-out
gate as not evaluated, with that reason, in both modes; the rate is still shown.
`opsbridge-bench-v2` stays reserved for the independently labelled corpus
(docs/evaluation-plan-v2.md).

| Split | Rules only, next action | Mock model, next action | Misses (safe / unsafe) | Disagreement (any axis) |
|---|---|---|---|---|
| Held-out | 36/40 | 36/40 | 4 / 0 each | none |
| Validation | 20/20 | 20/20 | 0 / 0 | none |
| Security | 7/7 | 7/7 | 0 / 0 | none |
| Dev | 37/37 | 37/37 | 0 / 0 | none |

The verdicts equal v1's. What changed is the evidence. In v1's recorded model requests, all
six mock investigations of security cases 303 and 304 said the invoice "could not be read
reliably ()". In the re-run, all six name the stored reason: no extractable text layer, or a
line amount that disagrees with quantity × price. The trials also record finding and citation digests, so replay compares
them. Eight records were sealed (ledger records 26–33, signed with the existing key). `make
eval-replay-check` replays every frozen plan and reproduces both, case by case.

## After the benchmark: the `har-pdf-v2` layout (3 December 2026)

The four held-out misses were one supplier layout that no pack mapping was written for. On 3
December 2026 a mapping for it was added (docs/pilot/supplier-format.md). That changes no
result on this page:
- **The frozen plans** replay with the supplier layouts onboarded by the day they were frozen
  (`manifest.layouts_as_of`), so their recordings reproduce as recorded: held-out 36/40 in both
  plans, case by case. Replayed with today's layouts, the v1 held-out split fails closed on
  fur-heldout-218, as a replay must when its inputs change.
- **The four cases read today** reach their labelled next steps on the rules path. That is not
  held-out evidence, and it is not added to the 36/40: the cases have been public since 15
  October, and the layout was mapped after their failure was documented.
- **The new layout was measured** on 16 fresh synthetic cases, labelled before its mapping
  existed (docs/pilot/supplier-format.md, section 5). Correct next step: 16 of 16 with the
  layout, 6 of 16 on `main`'s code. That is engineering evidence on synthetic cases, not a
  benchmark result.

## Limits

- Corpus: 104 synthetic cases (target ~120 not reached); labels written by the same agent
  that wrote the rules, from the policy text — not an independent business oracle.
- Mock responses only; the agent comparison measures the integration, not a model.
- Latency is local wall time on one machine; no cost was incurred or measured for real models.
- No confidence scores are reported; none are calibrated.
