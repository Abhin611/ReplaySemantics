# How the replay engine works

This explains Member 1's part of ReplaySemantics (`src/replay_core/`): how a case goes from an event log to a verdict, and why
the answer can be trusted. The policy, the correction arithmetic and the benchmark are Member 2's (`src/policy_engine/`); the
Shapley shares and the evidence are Member 3's (`src/attribution/`).

**The question it answers:** a posted invoice is wrong by a known amount. Several earlier events may have caused it. If we correct
some of them, do we always reach *one* total, whatever order we correct them in? Only then does it make sense to say who caused
how much.

## 1. The path of one case

```mermaid
flowchart LR
  A[OCEL 2.0 log] --> B[Object-centric graph]
  B --> C[Candidate events]
  C --> D[Locked and free pairs]
  D --> E[Replay every subset]
  E --> F{Do the orders agree?}
  F -->|yes| P[PASS]
  F -->|no, policy decides| O[POLICY-ORDERED]
  F -->|no, nothing decides| X[BLOCKED]
  P --> S[Shapley shares]
  O --> S
  X --> W[No shares given]
```

| Step | File | Result |
|---|---|---|
| Read the log | `ingestion.py`, `models.py` | Checked events and objects |
| Build the graph | `graph.py` | Events and objects as nodes, joined when an event touches an object |
| Find the candidates | `candidate_extraction.py`, `limits.py` | Earlier events that could have affected the invoice |
| Find the order constraints | `constraint_extraction.py` | Pairs whose order the log fixes, and pairs it leaves free |
| Replay | `replay.py` | The case after correcting a chosen subset in a chosen order |
| Check the orders | `confluence.py` | A verdict and a value for every subset |
| Run it all | `run_case.py` | One prediction per case, ready to score |

## 2. The graph and the candidate events

An object-centric log has no single "case" column: one invoice touches an order, a delivery and a customer at once. So the graph
has two kinds of node, events and objects, and an edge wherever an event touches an object. Two events are related only through an
object they share.

From the invoice, the search walks backwards. One **hop** is one step through a shared object. It collects earlier events until
`max_hops`, and keeps at most `max_events` of them if a limit is set.

**Nothing is dropped silently.** Trimmed events are listed, and the result is marked *partial* with the setting to raise. It is
*complete* only when no correctable event was left out and the kept events explain the whole recorded loss.

## 3. Locked pairs and free pairs

For two candidate events A and B:

- **Locked (an order-lock):** they touch the same object at different times, so the log already says which came first. The order is
  never changed.
- **Free (a permutable pair):** they share no object, or share it at the same instant. Nothing in the log fixes their order.

Locks chain: if A comes before B and B before C, then A comes before C. They are worked out on *all* reachable events before any
trimming, so removing a middle event cannot remove a lock.

A free pair is not automatically a problem. It is only a pair whose order must be tested.

## 4. Replay: correcting events one at a time

`ReplayOperator.replay(subset, order)` takes the case as posted and applies the corrections of the chosen events in the given order.
It returns the new total, the loss, the value `v(S)`, and every step in between.

```
net  = (gross − discounts + tax) × exchange rate + adjustments + rounding
v(S) = loss before correcting − loss after correcting the events in S
```

A correction puts the event's own input back to the policy value and recalculates **its own** stored amount from what the books say
at that moment. It does not re-post later documents. That is why order matters: tax corrected before the discount is worked out on
the old discount, and stays that way.

All money is exact `Decimal`, never floating point, so two orders either agree or they do not. The engine contains no money rules of
its own: it calls `apply_correction` and `compute_net` from the policy engine.

### A worked example: RSC-2026-00005

Posted total 1,591,417.96, correct total 1,838,050.73, loss 246,632.77. The discount `e2` and the tax `e3` are both wrong, and the
log does not fix their order.

| Corrected | Total | v(S) |
|---|---|---|
| nothing | 1,591,417.96 | 0.00 |
| `e2` | 1,754,260.73 | 162,842.77 |
| `e3` | 1,629,611.99 | 38,194.03 |
| `e2` then `e3` | 1,838,050.73 | 246,632.77 |
| `e3` then `e2` | 1,792,454.76 | (201,036.80) |

The last two rows differ by 45,595.97. Rule CO-03 of the policy puts the discount before the tax, so the case is **POLICY-ORDERED**
and the first of them is used. The shares are 185,640.755 for `e2` and 60,992.015 for `e3`, which add up to the loss.

## 5. The confluence checker

For **every** subset of the correctable events, the checker finds all the totals that the allowed orders can reach.

| What it finds | Verdict of the subset |
|---|---|
| One total | PASS |
| Several totals, and the policy fixes one order | POLICY-ORDERED |
| Several totals, and the policy does not | BLOCKED |

The case takes its worst subset's verdict. One BLOCKED subset blocks the case, because a Shapley share averages over all subsets
and one of them would have no defensible value.

When the orders disagree, the log's locks come first and the policy second. A policy rule that contradicts a lock is not applied; it
is reported.

### Trying every order without trying every order

Eight events have 40,320 orders. Going through them one by one would repeat most of the work, because many different orders lead to
the same books.

So the checker works with sets instead. For each set of events already applied, it keeps the **different states** reached, not the
orders that reached them. The next layer applies one more event to each state. Two orders that arrive at the same state are followed
once from then on. Nothing is sampled: every allowed order is covered.

To name the pairs responsible, it applies A then B and B then A at every reachable state and checks whether some way of finishing
gives different totals.

### More than 10 correctable events

The work grows very fast, so at most 10 events that affect each other are searched together. A larger case is first split into
**independent groups**. Two events belong to the same group when:

- one reads the other's stored amount (a tax reads the discounts), or
- their values are multiplied together (price × quantity, or an exchange rate and an amount it converts), or
- rounding could turn a small change in one into a different result for the other.

**Why splitting is allowed:** the total is a sum, and each group changes its own part of that sum. If no event in one group reads,
multiplies or rounds anything in another, one group's change is the same whatever the other groups do, before or after. So each
group is searched fully on its own and the changes are added. Anything that cannot be shown to be independent stays together.

| Correctable events | What happens |
|---|---|
| up to 10 | One full search |
| 11 to 16 | Split into groups, if no group has more than 10 events |
| anything larger | Refused with a message. Nothing is estimated. |

In RSC-2026-00065, 16 events split into one group of 7 and 9 events that stand alone. All 65,536 subsets still get a verdict and a
value. The replay graph shows the groups as coloured rings.

### A worked example: RSC-2026-00008, a BLOCKED case

Tax `e2` and rounding `e3` are both wrong. In one order the total is 1,025,900.31775, in the other 1,025,900.32. The policy of this
case (P-2026-Q3-003) orders nothing, so the subset, and with it the case, is BLOCKED and no shares are given.

The difference is 0.00225, less than a cent. The checker still counts it, because the project sets no tolerance: any limit would be
a business decision, not a calculation.

## 6. Corrections, swaps and edits

These look alike on the site but answer different questions.

| | Question | What changes |
|---|---|---|
| **Correction** | What should this have been? | Inputs go back to the policy values. Verdicts and shares use this. |
| **Swap** (`swap.py`) | What if the same documents had been posted in another order? | No input changes. Running them in the posted order gives back the original books. |
| **Edit** (`propagation.py`) | What if this value were different? | The value you type, and then everything that depends on it, once. |

`ledger.py` uses these to split a loss into the part caused by wrong inputs and the part caused by out-of-date posted amounts.

## 7. How we know it is right

| Check | Where |
|---|---|
| The checker agrees with a plain "try every order" program on every subset of a separate 28-case test benchmark, and with random locks | `tests/test_confluence.py` |
| The split search equals the unsplit search on the 60 smaller cases and on random cases | `tests/test_confluence_groups.py` |
| Values, verdicts and shares equal the sealed answers, which a separate program calculated | `replay_core.benchmark_run` |
| The benchmark numbers in the results chapter can be regenerated | `replay_core.phase2_results` |
| A pair that the log locks is never reported as order-sensitive | Checked while running; the program stops if it happens |

The sealed answers come from `reference_sim.py`, which imports nothing from the policy engine or the replay engine. Agreement
therefore means that two separately written programs reach the same result. Both were written by this team from the same money
model, so it does not prove that the model matches real accounting practice.

## 8. Limits

- Discounts are percentages. Fixed-amount discounts are not modelled.
- A case has at most one price, quantity, tax, currency and rounding event. Large cases are therefore made larger with adjustments,
  which are usually independent.
- Real SAP logs stop after the order constraints, because they contain no discount or tax fields. The site says "not applicable"
  rather than PASS.
- The first run of the 16-event case takes about 10 seconds or more, depending on the computer. After that it is remembered.

## 9. Run it yourself

```powershell
$env:PYTHONPATH="src"
.venv\Scripts\python -m replay_core.run_case --root data/benchmark --case RSC-2026-00005
.venv\Scripts\python -m replay_core.benchmark_run --root data/benchmark
```
