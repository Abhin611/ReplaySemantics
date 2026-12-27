# ReplaySemantics — Frontend

The project's only frontend: React + Vite, with React Router, Tailwind, React Flow and Recharts. It talks to the FastAPI backend in `src/api/`.

## Running it

The backend must be running first, and login needs a Firebase project. Both are covered in the [main README](../README.md#run-it).

```bash
npm install
npm run dev
```

Open http://localhost:5173.

Settings go in `.env.local` (copy `.env.example`): the Firebase web app config, and `VITE_API_BASE_URL` if the backend isn't at `http://localhost:8000`. If the backend isn't running, pages show a "couldn't reach the backend" message.

| Command | What it does |
|---|---|
| `npm run dev` | Start the dev server |
| `npm run build` | Build for production into `dist/` |
| `npm run preview` | Serve the production build |
| `npm run check:lib` | Run the 149 assertions on the page logic in `src/lib/` |

## What's real and what's preview

Every page calls the real backend unless the table says otherwise. Sample data is marked with a `PREVIEW` tag on screen (`src/components/PreviewTag.jsx`), and all of it lives in `src/data/mockData.js`.

| Page | Data |
|---|---|
| Landing, Login, Profile, Load log, History | Real (Firebase and `/api/me`, `/api/logs`, `/api/history`) |
| Dashboard | Real. On logs without blocked-case data the "Blocked Attributions" card keeps a fixed, `PREVIEW`-tagged number. |
| Cases | Real (`/api/cases`). Benchmark cases show their verdict; other logs show "stages 1–2b only". |
| Replay Console, Replay Graph | Real (`/api/cases/{id}/replay`) |
| Analysis | Real (`/situations`): Situation 1 is the original case, each later one is a swap or change from your history |
| Swap Scenario | Real (`/scenario`), with Show attribution and Edit available buttons |
| Edit Scenario | Real (`/analysis`, `/replay`, `/change`) |
| Policies | Real (`/api/policies`) |
| Attribution | Real. Shapley values, coalition table, best coalition (by count or by money), what-if attribution for a chosen order (`/attribution/what-if`), evidence downloads. |
| Audit Log, Settings | Preview |

## Themes

The palette button in the top bar offers four themes, remembered in this browser (`localStorage` key `rs:theme`) and applied
as classes on `<html>` by `src/lib/theme.js` (and by a small script in `index.html` before the first paint):

| Theme | Classes | Look |
|---|---|---|
| Light | none | The default |
| Dim | `dark dim` | Between light and dark: soft slate surfaces, light text |
| Dark | `dark` | Dark surfaces, light text |
| Ledger | `ledger` | The project theme: warm ledger paper, ink-navy text, ledger-green bar and buttons |

`src/theme-dark.css`, `src/theme-dim.css` and `src/theme-ledger.css` map the light colour classes the pages use to each
theme. They are generated: after adding new colour classes, run `python scripts/gen-dark-theme.py`. Shared surfaces
(page background, cards, inputs, buttons, the navigation bar) are set by hand at the end of `src/index.css`.

## Structure

```
src/
├── App.jsx                    routes; the login and active-log guards
├── lib/
│   ├── api.js                 the only file that talks to the backend
│   ├── firebase.js            Firebase setup
│   ├── session.jsx            signed-in user and active log
│   ├── SelectedCaseContext.jsx   selected case, shared across pages
│   ├── useApi.js              loading / error / refetch for api.js calls
│   ├── history.js             recording actions for History and Compare
│   ├── flow.js, graphLayout.js, ledger.js, scenario.js, verdict.js, paymentRoutes.js   page logic
│   ├── useReplaySpeed.js      replay animation speed
│   ├── format.js              currency and date formatting
│   └── theme.js               the four themes (Light, Dim, Dark, Ledger), saved in this browser
├── data/
│   └── mockData.js            all preview data
├── components/
│   ├── AppLayout.jsx, TopNav.jsx, TopBar.jsx    page frame and navigation (Views and System menus)
│   ├── SearchPalette.jsx, NotificationsMenu.jsx, ThemeMenu.jsx   search (Ctrl+K), the bell and the theme picker
│   ├── WhatIfAttribution.jsx, BestCoalitionCard.jsx   attribution for a chosen order; best coalition by count or money
│   ├── ChangeExplanation.jsx  why a total moved, in plain English (text from the backend)
│   ├── LoadLog.jsx            choosing an event log
│   ├── ReplayFlow.jsx, GraphStage.jsx, ReplayStrip.jsx, PipelineTimeline.jsx   the console flow
│   ├── PropagationReport.jsx   how a swap spreads
│   ├── graph/EventNode.jsx, NodePopover.jsx     graph nodes
│   └── ...                    cards, tabs, status states
└── pages/
    ├── Landing.jsx, Login.jsx, Profile.jsx, History.jsx
    ├── Dashboard.jsx, Cases.jsx
    ├── ReplayConsole.jsx, ReplayGraph.jsx, Scenario.jsx, Policies.jsx
    ├── Ledger.jsx             Analysis: situations and their comparison
    ├── EditScenario.jsx       edit any node and run it
    ├── Attribution.jsx        Shapley, coalitions, best coalition, evidence (Member 3)
    └── AuditLog.jsx, Settings.jsx      preview pages
```

## Replacing the preview data

When a real endpoint exists, add a function for it in `src/lib/api.js`, then swap the page's `mockData.js` import for that call. Attribution already uses real data, through `src/lib/attributionApi.js`.
