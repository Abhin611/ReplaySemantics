# Team demo script and viva questions

A 10-minute demo for the three of you, then likely questions with short answers. All cases are from the synthetic benchmark, so
the numbers below appear every time. Member 3's own notes go deeper on attribution:
[demo](member3_demo_script.md), [viva notes](member3_viva_notes.md).

## Before you start

1. Start the backend and the website ([README](../README.md)), sign in, and choose the **ReplaySemantics benchmark** log.
2. Open **Attribution** and choose `RSC-2026-00065` once. The first time takes 10 to 40 seconds. After that it is remembered until
   the backend is restarted.
3. Go back to the **Dashboard**. Keep the internet on: signing in needs it.

Fallback if the website fails: show the figures in `docs/report/figures/` and run
`python -m replay_core.run_case --root data/benchmark --case RSC-2026-00005`.

## The demo (10 minutes)

### 1. The problem (1 min, Abhin) · Dashboard

> "An invoice was posted with the wrong total. Several earlier steps were wrong, such as a discount and a tax. We want to know how
> much of the loss each one caused. But if we correct them in a different order, we can get a different total. Then the split is
> only a guess. Our system checks this first, and refuses to give a number when it cannot be justified."

Point at **65 cases** and **11 blocked**.

### 2. The test cases and the policy (1.5 min, Ashwathy) · Cases, then System → Policies

- **Cases:** click the tabs **PASS 16**, **POLICY-ORDERED 38**, **BLOCKED 11**.
- **Policies:** the policy is a file with rules such as "correct the discount before the tax". `P-2026-Q3-001` orders every pair that
  matters. `P-2026-Q3-003` orders nothing, which is why some cases are BLOCKED.

> "The right answers were calculated by a separate program and sealed. Our system never reads them."

### 3. A case where order matters (2 min, Abhin) · Replay Console

- Choose `RSC-2026-00005` and press **Run Replay**. The verdict is **POLICY-ORDERED**, with a loss of **246,632.77**.

> "Discount first gives 1,838,050.73. Tax first gives 1,792,454.76. That is a difference of 45,595.97 from order alone. The policy
> says discount first, so we may continue."

### 4. The split (1.5 min, Rohit) · Attribution, same case

- Shares: **e2 discount 185,640.755**, **e3 tax 60,992.015**. Together they are exactly the loss.
- Scroll to **Best coalition**. Point out the note that every correction still counts as 1.

### 5. A case where we refuse (1.5 min, Rohit) · Attribution

- Choose `RSC-2026-00008`. It says **BLOCKED** and **Attribution withheld**. No shares appear anywhere.

> "The policy does not say whether tax or rounding comes first, and the two orders disagree. A simple method would still print a
> number here. Ours gives the reason instead."

### 6. A large case (1 min, Abhin) · Replay Graph

- Choose `RSC-2026-00065`: 16 correctable events. Purple rings mark the 7 that affect each other. The other 9 stand alone.

> "Trying every order of 16 events is impossible. We show that the groups cannot affect each other, search each one completely, and
> add the results. Nothing is estimated."

### 7. What if? (1 min, Abhin) · Edit Scenario

- Choose `RSC-2026-00005`. Click **e3 Apply Tax Code**, type `0.28`, and press **Run**. The total becomes **1,629,611.99**.

> "One correct tax rate recovers 38,194.03. Correcting the discount as well recovers everything."

### 8. The result (30 s, Ashwathy)

> "All 65 cases match the sealed answers. The two simple methods get the verdict right in 25 percent of cases, and both give
> numbers for all 11 cases where no number is justified."

## Viva questions

### The idea

**What is new here?** Shapley values and replay already exist. We check that the replay has one defensible result *before* using
Shapley, and we refuse when it does not.

**What do the three verdicts mean?** PASS: every allowed order gives the same total. POLICY-ORDERED: orders differ, but the policy
says which one counts. BLOCKED: orders differ and the policy does not decide.

**Why not simply always use one fixed order?** That hides the problem. On our valid cases a fixed order gives the same shares as we
do, because it is the order the policy uses. But it also gives numbers for all 11 BLOCKED cases, and it never says that 38 other
answers depend on the policy.

**So is your method no more accurate than the fixed order?** On valid cases, correct, the numbers are equal. The gain is knowing
when the number is not valid. Against an equal split we are also more accurate: it was wrong in 43 of 54 valid cases.

**Do you prove what caused the loss?** No. We calculate how much each correction recovers under a given policy. We do not claim
real-world cause, blame or fraud.

### The replay engine (Abhin)

**What does a correction do?** It puts one event's input back to the policy value and recalculates that event's own stored amount.
It does not re-post later documents. That is why order matters.

**How do you check every order when 8 events have 40,320?** We keep the different states reached, not the orders. When two orders
reach the same state, we follow it once. Every allowed order is still covered.

**Why is it safe to split a case into groups?** The total is a sum. If no event in one group reads, multiplies or rounds anything in
another, each group changes its own part by the same amount whatever the others do. If we cannot show this, the events stay
together. On the 60 smaller cases and 250 random ones, the split and the full search gave identical results.

**Why a limit of 10 and 16?** The work doubles with each event. 16 events already mean 65,536 subsets. Above the limit we refuse.

**What is a locked pair?** Two events that touch the same object at different times. The log already shows which came first.

**Does a free pair mean the result is unclear?** No. It only means the order must be tested. Many free pairs give the same total
both ways.

**Why does one BLOCKED subset block the whole case?** A Shapley share averages over all subsets. If one has no defensible value, the
average has none either.

**Swap or correction: what is the difference?** A correction changes a wrong input. A swap changes no input. It only asks what the
total would be if the same documents had been posted in another order. That is why the Swap page shows a different figure
(44,559.70) from the correction example (45,595.97) for case 00005.

**Why Decimal and not float?** Floats add tiny errors, and two equal totals could then look different and block a case wrongly.

**What if the search does not look back far enough?** It can miss events and wrongly say PASS. So the website uses the whole graph by
default, and says "partial" when something is left out.

### Policy and benchmark (Ashwathy)

**Why synthetic data?** To mark an answer we need the true answer. Real logs do not record what would have happened otherwise.

**You wrote both the system and the answers. Is that fair?** It is a real limit and we state it. The reference program is separate
code, so agreement shows our calculation is correct for this model. It does not show that the model fits every company.

**Is 100 percent suspicious?** Both programs calculate the same definitions exactly, so a correct one should reach 100 percent. It is
a correctness check, not a prediction score.

**Case 00008 is blocked over 0.00225. Is that sensible?** We set no minimum difference, because what is too small to matter is a
business decision. In the other ten BLOCKED cases the orders differ by at least 109.66.

**Why does every correction cost 1?** Realistic costs are not agreed yet. The selection itself was tested with varied costs and chose
the best option every time.

### Attribution and evidence (Rohit)

**Why Shapley?** It considers every combination, so the credit does not depend on who is counted first, and the shares add up exactly
to the loss.

**What does the evidence packet prove?** That its contents have not been changed since it was made, and that the shares follow from
the values inside it. It does not prove that the original log was true.

**What about real SAP data?** We used a real SAP log to find events and order constraints. It has no discount or tax fields, so we
give no verdict or loss for it.
