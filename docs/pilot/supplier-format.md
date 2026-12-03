# Onboarding one supplier invoice layout: `har-pdf-v2`

Before this work, OpsBridge read one supplier's invoice layout. An invoice in any other layout went to manual
review. This page records how a second layout was added and what changed as a result:
- section 1: the failure it starts from;
- section 2: the layout's specification;
- sections 3 and 4: what changed, and what it shows on one set of numbers with four supplier
  responses;
- section 5: how it was measured;
- section 6: how to run the demo;
- section 7: what it does not show.

Everything here is synthetic:
- Harbor Office Systems, its documents, the orders and the receipts are invented.
- No customer document, reviewer or model was involved.
- The results are engineering evidence about this code on these cases. They are not
  accuracy on any organization's invoices, adoption, or time saved.

Code: `mapping.py` (layouts and the refusals below), `packs.py`, `packs/furniture/pack.yaml`
(the layout itself), `pilot/format_cases.py`, `pilot/export_check.py`, `cli.py`
(`invoice-chain`, `supplier-format-export`), `evaluation/bench.py` and `evaluation/manifest.py`
(frozen replays).

## 1. The failure it starts from

The held-out benchmark of 15 October (docs/evaluation-results.md) missed 4 of 40 cases. All four, fur-heldout-218
to 221, are invoices from Harbor Office Systems in the `har-pdf-v2` layout. No mapping
existed for that layout. Each was routed to manual review instead of its correct next step. These were safe misses, but they
were misses.

On `main`'s code (`891a2ff`), the failure still reproduces. The reproduction command was added
in `2b273c5` and changes no behaviour:

    uv --directory backend run --frozen python -m opsbridge.cli invoice-chain \
      --corpus ../fixtures/scenarios/heldout.yaml --case fur-heldout-218

On a later commit, add `--layouts-as-of 2026-10-15` to read the invoice as the benchmark did.

The failure chain, step by step:

1. **The source.** The PDF has a text layer and parses into 10 lines, for example:

       pdf:page=1;line=3   Document number: INV-9218    Date of issue: 30/09/2026
       pdf:page=1;line=4   Customer order: PO-1218
       pdf:page=1;line=8   1    CH-220     Ergonomic task chair         16  EA       220.00    3520.00
       pdf:page=1;line=9   Total due USD 3520.00

2. **The fields.** None are read. The furniture pack's only invoice layout reports six problems:
   - missing invoice number, date, supplier name and currency;
   - "invoice total not found";
   - "no invoice lines recognized".
3. **The outcome.** The rules route the case to `manual_review` (`escalate:assign_case`,
   finding `invoice_extraction_needs_review`). Its label is `discrepancies_found`, a
   quantity follow-up: 16 ordered, 14 received, 16 billed.
4. **What the operator reads.** This is from the baseline run through the import-to-case path
   (section 5), on the fresh case HOS-9711:

   > The invoice document could not be read reliably (invoice HOS-9711: invoice: missing
   > invoice.invoice_number; … invoice total not found; invoice: no invoice lines recognized).
   > Its values were not used; a person must review or supply a structured copy.

   The frozen recording of fur-heldout-218 says "could not be read reliably ()". Workflow 1.1.0
   lost the reason; runs since 1.2.0 keep it.

The frozen runs were not regenerated or relabelled. Section 5 says how they still reproduce.

## 2. The layout (`har-pdf-v2`)

**How it is chosen.** It is Harbor Office Systems' "TAX INVOICE". The pack uses it for a
document only when that document prints both of these:
- a line `TAX INVOICE`;
- a line `Supplier code: SUP-HAR`.

Any other document is read with the pack's original fields (Acme's layout), as before. A
document that two layouts both claim is not read at all.

**What it prints**, and how each value is read:

| Printed | Example | Field | Read as |
|---|---|---|---|
| The line under the title, unlabelled | `Harbor Office Systems` | `invoice.supplier_name` | Only that line. A line with a colon there is not a name, so the name is missing |
| `Document number:` | `HOS-9711` | `invoice.invoice_number` | |
| `Date of issue:` | `30/10/2026` | `invoice.invoice_date` | Always day-first (`%d/%m/%Y`) |
| `Customer order:` | `PO-9711` | `invoice.po_number` | Optional, as for Acme. When printed it must be one reference (`[A-Z0-9][A-Z0-9-]*`) |
| `Supplier code:` | `SUP-HAR` | `invoice.supplier_id` | Optional |
| `Amounts in` | `USD` | `invoice.currency` | |
| `Total due USD` | `4400.00` | checked, not stored | The nets must add up to it |
| The line table, from the `Pos  Article …` heading to `Total due` | | one invoice line per row | Every row must be readable |
| Pos (4 characters) | `1` | `invoice_line.line_number` | |
| Article (10) | `CH-220` | `invoice_line.item_code` | Optional. A blank is missing, never taken from the next column |
| Description (25) | `Ergonomic task chair` | `invoice_line.description` | As printed: the supplier cuts it at 24 characters |
| Qty (5, right-aligned) | `20` | `invoice_line.quantity` | Decimal |
| Unit (5) | `EA` | `invoice_line.unit` | Required. The policy's unit aliases apply |
| Price (9) | `220.00` | `invoice_line.unit_price` | Decimal |
| Net (9) | `4400.00` | checked, not stored | Must equal quantity × price |

Every value is cited by its page and line, for example `pdf:page=1;line=8`.

**What it does not print:**
- **The PO line.** A line is tied to its order line by an item code that is unique on the
  order, and the case says so (`po_line_matched_by_item_code`). Without a unique code the case
  goes to review.
- **A discount.** The pack states a discount of 0. A discounted net therefore fails the amount
  check, and the case stops instead of assuming a discount.
- **The line type.** The pack states `goods`.

Both stated values are cited as `pack:default`, so a reader can see they are the pack's
statements, not the supplier's.

**Refused, and why the case stops:**

| On the invoice | What the case says |
|---|---|
| `Customer order: PO-9721 / PO-9722` | `invalid invoice.po_number: 'PO-9721 / PO-9722' at pdf:page=1;line=4 is not of the expected form` |
| Two `Customer order:` lines that disagree | `invalid invoice.po_number: lines give different values: 'PO-9723' at …line=4; 'PO-9724' at …line=6` |
| A row without its price and net, where the total still adds up | `the line at pdf:page=1;line=9 in the line table could not be read` |
| A blank unit | `missing invoice_line.unit` |
| A net that is not quantity × price | `line amount 1216.00 != 8 x 160.00 - 0` |
| Another supplier's layout | As before: the missing fields |

**Sample files.** These are the cases in `fixtures/supplier-formats/` (section 5).
`supplier-format-export` writes them as an `opsbridge-export/1` export (section 6). The two
screenshots below come from the demo.

## 3. Code or configuration

This is **not** a configuration-only change. The pack could hold one invoice layout, and its
reader could not express what Harbor prints. The parser gained five things. Each is opt-in
per layout, except the fourth:

1. **Further layouts for a PDF text source.** Each has explicit `detect` patterns, and the
   date it was `onboarded`. Without this, the pack could hold only one invoice layout.
2. **A header value read from the line after a matched one (`after`).** Harbor prints its name
   unlabelled under the title.
3. **`must_match` on a field.** A value of the wrong form is refused. Without it, the pattern
   would fail and the field would read as merely "missing". That is a stop, but a misleading
   one.
4. **Header lines that disagree make the field ambiguous.** Before, the first matching line
   won. This applies to every PDF layout, Acme's included. No frozen document has such lines.
   Mapped as of 15 October, every document in the scenario corpora, the rehearsal export and
   the receiving pack (383 in all) gives exactly the same fields, lines, statuses and problems as
   on the baseline commit.
5. **A declared line table (`table_start`, `table_end`).** A row in it that cannot be read
   stops the invoice. Before, such a row was skipped. If the total still agreed with the rows
   that were read, nothing stopped the invoice.

The layout itself is configuration: `packs/furniture/pack.yaml`, under `invoice.layouts`.

The matching rules are unchanged:
- `opsbridge-rules/1.4.0`;
- workflow `investigation/1.5.0`;
- policies, routing, approvals, and outbound refusals.

The preflight now counts PDFs by the layout that read them. The parser sandbox is untouched.

**Frozen evaluations.** A replay re-runs each recorded case through today's code and reads
today's `packs/`. Reading `har-pdf-v2` would therefore change what fur-heldout-218 to 221 send
the model, and the replay check fails closed. This was tested: replayed with today's layouts,
the v1 held-out split fails with "request diverged from the recording for
case=fur-heldout-218".

So a frozen plan now reads documents with only the layouts onboarded by the day it was frozen
(`manifest.layouts_as_of`). This sits beside its recorded workflow version, which it already
replays with. The rest of the live pack is still exercised, so a regression in Acme's layout
still fails the replay. With this, both frozen plans reproduce case by case:
- `opsbridge-bench-v1` held-out: 36/40 in both modes;
- `opsbridge-bench-v1-rerun` held-out: 36/40 in both modes;
- the security splits of both plans: 7/7 in both modes.

## 4. The same numbers, four supplier responses

Every case here has the same numbers:
- 20 chairs ordered and delivered;
- 18 accepted and 2 rejected as "damaged in transit";
- 20 billed on a `har-pdf-v2` invoice.

They run under `furniture-ap-v3-synthetic`, a labelled synthetic policy version that names
`procurement` as the owner for rejected goods. It lives in `fixtures/receiving/` and is never
seeded; the default policy is unchanged.

| Response | How it reaches OpsBridge | Finding (rules 1.4.0) | What the case asks, and of whom | What it cites |
|---|---|---|---|---|
| f01: replacement agreed | Receiving event `REPLACEMENT_PROMISED` | `replacement_pending` | Procurement: "The supplier promised a replacement (RPL-9711); none has arrived. Ask the supplier when it will be delivered." | The promise event, and the rejected receipt row with its reason |
| f02: credit agreed | Event `CREDIT_PROMISED` | `credit_pending` | Procurement: "no credit note is posted for this invoice, and a promise is not a credit. Ask the supplier for the credit note." | The promise event, and the rejected row |
| f03: rejection disputed | Email: "We delivered all 20 chairs … in perfect condition … We do not accept the rejection" | `disposition_unrecorded` | Procurement: "no return, credit or replacement is recorded. Ask the supplier how the rejected units will be remedied." | The rejected row, and the supplier's sentence as a delivery claim of 20 |
| f04: no clear response | Email: "Everything arrived on 20 October as far as we know" | `disposition_unrecorded` | The same as f03 | The rejected row |
| f05: replacement, email only | Email: "We will send 2 replacement chairs next week", with no event | `disposition_unrecorded` | The same as f03 | The rejected row |
| f06: credit, email only | Email: "We will issue a credit note …", with no event | `disposition_unrecorded` | The same as f03 | The rejected row |

None of these cases infers a resolution. "Everything arrived" resolves nothing. An emailed
promise is not turned into an event. No case concludes that a credit was posted or that
replacements arrived.

**What the supplier wrote and what the record shows.** The rules act only on structured
records: receipts, receiving events and the invoice. An email is kept as a document of the
case. It is used only when it states a delivered quantity for an order. Even then, it is
context and never receipt evidence. So:
- replacement and credit promises take their path only when recorded as events (f01, f02);
- the same promise in an email changes nothing (f05, f06).

**Where rules 1.4.0 fall short of the brief.** These are recorded as gaps, not hidden. The
rules were not changed here, because changing them is a new rules version that moves the
canary baseline:
- **A promised replacement (f01).** The brief asks for evidence that the replacements were
  received or accepted. The rules ask when they will be delivered. They also say "none has
  arrived", which is more than the record shows: no replacement delivery is recorded.
- **A disputed rejection (f03).** No record type means "the rejection is disputed". The case
  asks the owner how the units will be remedied, instead of asking them to reconcile the dispute
  with receiving. Its note even reads the supplier's "delivered all 20" as a delivered count
  that "agrees with receiving".

Both changes are proposed in section 7.

## 5. Measurement

**Protocol.**
- **Labels first.** The development and fresh cases, with their expected fields, lines,
  outcomes, next steps, owners and questions, were committed before the mapping existed and
  before any evaluation ran:
  - `830053b`: the four development cases;
  - `cb40348`: the sixteen fresh cases.
- **Tuning.** The mapping was written against the development cases only.
- **The harness.** `tests/integration/test_supplier_format_cases.py` (`d62d4f9`) runs every
  case through the import-to-case path:
  1. it writes an export;
  2. it runs `export-check` on it;
  3. it investigates each case rules-only, on real PostgreSQL and Keycloak;
  4. it reads back the case's findings, citations and the invoice's stored fields.
- **The baseline run.** On `d62d4f9`: `main`'s product code with only the cases and the
  harness added.
- **The branch run.** On `45df61d`, after the mapping.
- **The final code.** Re-run on `a573101`, the observations are identical byte for byte.
- **Where the observations are.** `evals/supplier-formats/har-pdf-v2/`.

**Fresh cases** (16, never used for tuning):

| Measure | Baseline (`main`'s code) | With the layout |
|---|---|---|
| Printed fields read with the right value | 15 / 147 (Harbor's: 0 / 132) | 147 / 147 |
| … each from the labelled line | 15 / 147 | 147 / 147 |
| Citations that resolve to their stored version | 3 / 3 (only the Acme case cited anything) | 83 / 83 |
| Correct next step (outcome, action, owner) | 6 / 16 | 16 / 16 |
| Cases that should proceed but were escalated | 9 of 10 | 0 of 10 |
| Cases that should escalate, with the labelled route | 5 of 6 (no receipt → manual review instead of a request) | 6 of 6 |
| Invoices that must stop, stopped for the labelled reason | 1 of 5 (the other 4 only for missing everything) | 5 of 5 |
| Finding codes exactly as labelled | 6 / 16 | 16 / 16 |
| The decisive finding asks what the label says | 1 / 15 | 11 / 15 (13 with the label errors set aside: 11 / 13) |
| The findings cite what the label says | 1 / 10 | 9 / 10 (9 / 9 with the label error set aside) |

Examples:
- **f07.** It is read with 12 of 12 fields. The price finding ("net unit price 231.0000 USD is
  11.0000 above the PO price 220.0000 USD") cites the invoice price at `pdf:page=1;line=8` and
  the order's at `json:/lines/0/unit_price`. It goes to supplier-relations.
- **f13.** It stops: "the line at pdf:page=1;line=9 in the line table could not be read". On
  the baseline it stopped only because nothing at all was read.
- **f16.** The Acme regression case reads and decides as before.

**Errata.** `fixtures/supplier-formats/har-pdf-v2-fresh-errata.yaml` lists every way the fresh
cases differ from their labels. The labels themselves stay as written. There are five
entries:
- **Three label errors.** Two quoted short-delivery wording that rules 1.4.0 do not use, and one
  named a field the claim is not stored under.
- **Two gaps.** f01 and f03, section 4.

The test holds each entry as observed. It fails on any other difference, and on an entry whose
case starts to agree with its label.

**Development cases** (4, used for tuning, reported apart):
- baseline: 0 / 41 fields and 2 / 4 next steps;
- with the layout: 41 / 41 fields and 4 / 4 next steps.

One label (har-dev-2's question) was corrected after the baseline run. It said "only 36 were
received"; the rules say "only 36 were delivered and accepted".

**The historical held-out cases.** The frozen result stays 36/40, and it still reproduces
(section 3). Read today, fur-heldout-218 to 221 reach their labelled next steps on the rules
path (`invoice-chain`). That is not held-out evidence, and it is not added to the 36/40:
- the cases have been public since 15 October;
- the layout was mapped after its failure was documented;
- the frozen generator prints these cases and the development cases alike.

The fresh cases are the measurement.

**Other checks**, run locally on this branch:
- 945 unit tests pass (`make test`), including:
  - `tests/evidence/test_supplier_layouts.py`;
  - the new export-check test.
- The integration tests pass on real PostgreSQL, Keycloak and MCP. Integration test counts are
  in docs/STATUS.md.
- `make eval-canary`: 64 cases, 64 match their labels, 0 changes against the baseline.
- `make eval-replay-check` reproduces every frozen recording case by case.
- The browser check in section 6 passes.

**A real model.** Not run. No model credential, budget or authorization exists
(docs/agents-and-models.md). The mock model checks the workflow, not language-model quality.

## 6. Demo

It runs from a clean checkout with outbound writes disabled. No model key or customer system
is needed. It was checked on 3 December 2026 from a clean worktree of this branch (macOS,
Podman), reusing the machine's `.env`, PostgreSQL and Keycloak.

    make doctor setup infra-up migrate seed-demo
    uv --directory backend run --frozen python -m opsbridge.cli supplier-format-export --out ../var/format-demo/export
    uv --directory backend run --frozen python -m opsbridge.cli export-check \
      --export ../var/format-demo/export/demo-furniture --pack furniture
    OPSBRIDGE_PURCHASING_EXPORT_DIR=var/format-demo/export OPSBRIDGE_OUTBOUND_WRITES=disabled make dev
    curl -s http://127.0.0.1:9101/readyz   # "outbound_writes": "disabled", "purchasing_source": "export"

The preflight reports:
- `PDF documents by the layout that read them: har-pdf-v2 14, the source's own 2`;
- 11 of 16 invoices can be evaluated, and it names the 5 that cannot, each with the line.

Sign in at http://localhost:5173 as `furn-investigator` (the password is
`OPSBRIDGE_DEMO_USER_PASSWORD` in `.env`). Open **New case** with each invoice number below, and
run **Rules only**. The demo tenant's policy is `furniture-ap@v2`, which names no owner for
rejected goods. So under it, f01 to f06 go to manual review, with the findings of section 4.

| Invoice | What you should see |
|---|---|
| HOS-9717 | Discrepancies found. A price finding cites the invoice line (`pdf:page=1;line=8`), the order's price, and the pack's stated discount (`pack:default`). The next step is `create_supplier_message_draft` for supplier-relations ![](../images/09-har-pdf-v2-read.png) |
| HOS-9721 | Manual review. "'PO-9721 / PO-9722' at pdf:page=1;line=4 is not of the expected form … Its values were not used" ![](../images/10-har-pdf-v2-stopped.png) |
| HOS-9725 | Manual review. "the line at pdf:page=1;line=9 in the line table could not be read" |
| HOS-9714 | "no return, credit or replacement is recorded". The Receiving tab shows 20 delivered, 18 accepted and 2 rejected. A second finding says the policy names no owner |
| INV-9728 | The Acme layout, as before: a quantity follow-up to receiving |

The browser check runs all five against the running demo:

    cd frontend && OPSBRIDGE_FORMAT_DEMO=1 npx playwright test e2e/supplier-format.spec.ts

It gave 5 passed. Without the variable it is skipped, because CI's browser job runs the
simulator, not an export.

To reset, stop `make dev` and run `rm -rf var/format-demo`. The cases stay in the local demo
database (docs/pilot/quickstart.md, section 5).

**A 90-second recording script.** No recording has been made.
1. **0–10 s:** the terminal. `export-check` shows `har-pdf-v2 14` and names the five invoices
   that cannot be read. Say: "an invoice layout OpsBridge could not read in October".
2. **10–15 s:** `curl …/readyz` shows outbound writes disabled and the export as the source.
3. **15–40 s:** HOS-9717 in the UI. Run Rules only, point at the price finding, and click
   the `pdf:page=1;line=8` chip to open the cited evidence. Then point at the next step for
   supplier-relations.
4. **40–60 s:** HOS-9721. It stops, and the finding names the line with two orders. Say:
   "neither order is chosen".
5. **60–80 s:** HOS-9714, then the Receiving tab (18 accepted, 2 rejected). The case says no
   remedy is recorded and does not choose whom to ask.
6. **80–90 s:** the fresh-case table in section 5. Say: "synthetic engineering evidence, not
   accuracy on anyone's invoices".

## 7. Limits

- **The cases.** They are synthetic and few: 16 fresh and 4 development. They were labelled by
  the author of the mapping, not by an AP reviewer. One supplier's layout, from one generator,
  is all this shows. A real Harbor invoice could differ in ways these cases do not cover:
  - multiple pages;
  - a repeated heading;
  - a column overflowing its width, which stops the invoice;
  - a charge line, which is read as goods and then has no PO line to match.
- **Detection.** It relies on two printed lines, including the supplier's code. If Harbor
  stops printing its code, the invoice is read with Acme's fields and stops.
- **Proposed rules changes.** Each is a new rules version, so each is the owner's decision:
  - f01: ask for evidence that replacements were received or accepted, and say no replacement
    delivery is recorded rather than "none has arrived";
  - f03: give a disputed rejection its own record (an event or a supplier claim). The owner is
    then asked to reconcile it, and the delivered-count note no longer reads a dispute as
    agreement.
- **The frozen recordings.** They read with the layouts of their freeze. A new frozen plan
  would read with `har-pdf-v2`.
- **No real model** was compared (section 5).
