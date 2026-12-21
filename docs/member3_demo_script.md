# Member 3 — Live Demo Script (8–10 Minutes)

## Before You Start (2 Terminals)

Terminal 1 (backend):
```powershell
$env:FIREBASE_PROJECT_ID="replaysemantics"
$env:PYTHONPATH="src"
C:\Users\rohit\Desktop\ReplaySemantics\.venv-x64\Scripts\python -m uvicorn api.app:app --port 8000
```

Terminal 2 (frontend):
```powershell
cd frontend
npm.cmd run dev
```

Open `http://localhost:5173`, sign in, and open the **ReplaySemantics benchmark (synthetic)** sample log.

## Walkthrough

### 1. Opening & Scope (1 min)
- State Member 3's role: *exact Shapley attribution, coalition tables, evidence artifacts, cost-constrained optimization, and tamper-evident hash-chain integrity*.
- Emphasize: *we never rewrite Member 1's replay core or Member 2's policy engine — we reuse their outputs directly.*

### 2. PASS Case — `RSC-2026-00010` (2 min)
- Open **Attribution** → select `RSC-2026-00010`.
- Show: Verdict `PASS`, `Attribution eligible`, exact efficiency badge, 3 bars (`e2: 28,997.04`, `e3: 22,791.08`, `e4: 10,279.12`) summing exactly to `62,067.24`.
- Scroll to **Coalition Table**: 8 unique subsets (`2^3`), click **Export CSV**.
- Point out **Synthetic units (not EUR)** label.

### 3. POLICY-ORDERED Case — `RSC-2026-00005` (1.5 min)
- Switch to `RSC-2026-00005`.
- Show the amber `POLICY-ORDERED` banner naming which policy rule(s) resolved the ordering conflict.
- Point out that attribution **is** allowed because policy uniquely settles the order.

### 4. BLOCKED Case — `RSC-2026-00008` (1.5 min)
- Switch to `RSC-2026-00008`.
- Show the red `BLOCKED` card: reason code `ORDERS_DISAGREE_NO_POLICY_ORDER`, disagreeing pair `e2 / e3`.
- Highlight: **zero numeric Shapley bars, zero marginals, disabled optimizer, `unavailable` evidence artifact**. No misleading blame!

### 5. Cost-Constrained Best Coalition & Swap Scenario Highlight (1.5 min)
- Switch back to `RSC-2026-00010`. Change Budget to `2`, click **Optimize**.
- Point out the honest amber badge: **`using placeholder uniform costs`** (Member 2 blocker: all policy costs are currently `1`), plus the **runner-up** explanation.
- Open **Swap Scenario** on a `POLICY_ORDERED` case → tick **Highlight cost-constrained best coalition**.
- Point out the legend: **`selected corrections (not an execution order, not a swap)`** — indigo dashed halo vs green/amber execution arrows.

### 6. Evidence Packet Download & Hash-Chain Tamper Demo (1.5 min)
- On **Attribution**, click **Copy JSON** or **Download Packet** in **Evidence Artifact**.
- In PowerShell, show tamper detection live:
```powershell
$env:PYTHONPATH="src"
C:\Users\rohit\Desktop\ReplaySemantics\.venv-x64\Scripts\python -c "import copy,json; from attribution.packet import verify_evidence_packet; p=json.load(open('docs/examples/member3/pass_RSC-2026-00010_packet.json')); print('original valid:', verify_evidence_packet(p)['valid']); q=copy.deepcopy(p); q['supporting_calculations']['realized_loss']='0'; print('tampered valid:', verify_evidence_packet(q)['valid'], verify_evidence_packet(q)['errors'][:1])"
```

### 7. Benchmark Harness Results & Close (1 min)
- Show `docs/attribution_evaluation_summary.md`:
  - ReplaySemantics: **1.00 accuracy, 0.00 false attribution, 1.00 BLOCKED rejection, 1.00 exact efficiency**.
  - Naive sequential: **0.2667 accuracy, 0.1833 false attribution, 0.00 BLOCKED rejection**.
  - Naive split: **0.2667 accuracy, 0.2333 false attribution, 124,547.55 max error**.
- Note real VBFA logs cleanly return HTTP `422` (`not applicable`).
