# Expo runbook (Sat Dec 5, 2026) — DRAFT

How to set up, start, check and demo JUTTI.AI / RestroPilot on expo day, and
what to do when something breaks. Owner: Ronish (AI layer). Draft for the
team meeting; items marked **TBD** need a team decision.

## 1. What runs where

**Plan: one machine, the M5, runs everything.** Expo Wi-Fi is unknown, so
nothing on the main demo path depends on the network. The M1 is the backup
laptop and slide machine.

| Process | Port | Start from | Needs internet |
| --- | --- | --- | --- |
| PostgreSQL 16 | 5432 | `brew services start postgresql@16` | No |
| Ollama + `qwen3.5:9b` | 11434 | Ollama app | No |
| Backend (development app) | 8000 | `backend/.venv` | No |
| Agent API | 8001 | root `.venv` | No (except supplier check) |
| Frontend (Vite) | 5174 | `frontend/` | No |

Works fully offline: sales, comparisons, top dishes, stock, waste, forecast,
shortages, policy search (RAG), daily briefing, review watch (sample reviews).
Needs internet: **supplier check** (Tavily web search) and the **cloud model
fallback** (TBD, being built). Without internet they say "unavailable"; they
never invent results.

## 2. One-time setup on the M5 (by Thu Dec 3, 6 pm freeze)

1. Clone the repo, check out `main` at the freeze commit.
2. Install: Homebrew `postgresql@16`, Python 3.12 (and 3.10 or 3.12 for the
   agent), Node 24 (`frontend/.nvmrc`), Ollama. `ollama pull qwen3.5:9b`.
3. Database: create role + database `restropilot`, put `DATABASE_URL` in the
   root `.env`, then load the takeaway history (CSVs from Swagat's zip, never
   committed):
   ```sh
   .venv-data/bin/python scripts/setup_takeaway_demo.py --source <takeaway CSV folder>
   ```
   This migrates, loads orders up to **2026-12-05**, builds the forecast for
   **Dec 6–12**, opens the stock ledger (so invoice receipts work) and writes
   `frontend/public/takeaway/summary.json` (not in Git). Re-running it on an
   existing database is safe: open ingredients are skipped.

   Then take a **clean backup** (the invoice demo really adds stock, so this is
   how we reset it):
   ```sh
   pg_dump -Fc restropilot > ~/expo-clean.dump
   ```
4. Python environments:
   ```sh
   python3 -m venv .venv && .venv/bin/pip install -r agents/requirements.txt
   cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt && cd ..
   ```
5. Frontend: `cd frontend && npm ci`.
6. Root `.env` (copy `.env.example`), agent part:
   ```sh
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_MODEL=qwen3.5:9b
   AGENT_SKILLS=on
   RESTROPILOT_API_BASE_URL=http://127.0.0.1:8000/api/v1
   RESTROPILOT_RESTAURANT_ID=2
   RESTROPILOT_TIMEZONE=America/Los_Angeles
   TAVILY_API_KEY=<Ronish's key>
   ```
7. Run every check in section 4 once. Then do the **Wi-Fi-off rehearsal**
   (section 6) before the freeze.

## 3. Expo-day start (60 minutes before doors)

If anyone tried the invoice demo after the backup, reset the stock first
(stop the backend if it's running):
```sh
pg_restore --clean --if-exists -d restropilot ~/expo-clean.dump
```

Machine prep: power adapter in, **Do Not Disturb on**, close other apps, turn off
auto-updates, run `caffeinate -dims` in a spare Terminal tab, Wi-Fi off unless
showing supplier check.

Start in this order, one Terminal tab each, from the repo root:

```sh
brew services start postgresql@16
```

```sh
CORS_ALLOWED_ORIGINS='["http://localhost:5174"]' backend/.venv/bin/python -m uvicorn --factory app.main:create_legacy_development_app --app-dir backend --host 127.0.0.1 --port 8000
```

```sh
CORS_ALLOWED_ORIGINS='["http://localhost:5174"]' .venv/bin/python -m uvicorn agents.api:build_app --factory --host 127.0.0.1 --port 8001
```

```sh
VITE_DATA_MODE=demo VITE_API_BASE_URL=http://localhost:8000/api/v1 VITE_AGENT_MODE=api VITE_AGENT_BASE_URL=http://localhost:8001/api/v1 VITE_DEMO_SALES_DETAIL=true npm --prefix frontend run dev -- --port 5174 --strictPort
```

Open **http://localhost:5174** (exactly `localhost`, not `127.0.0.1`: the
agent only accepts that origin). The backend must be the **development app**
(`create_legacy_development_app`); the normal app 404s the agent's routes.

## 4. Checks before anyone walks up

| Check | How | Expect |
| --- | --- | --- |
| Model | `curl -s localhost:11434/api/version` | a version number |
| Backend | `curl -s "localhost:8000/api/v1/restaurants/2/dashboard/summary?start_date=2026-11-23&end_date=2026-11-29"` | 142 orders, `"4740.55"` |
| Agent | Ask the warm-up question below in the Assistant | answer with evidence cards |
| Dashboard | Open the dashboard | daily sales chart and top dishes table visible |

**Warm-up:** ask "What were sales last week?" once and wait. The first answer
loads the model (20–30 s); later ones take about 3–10 s, skills about 30 s.
Expect **$4,740.55 from 142 orders, Nov 23 – Nov 29**. After that the model stays
loaded: the agent asks Ollama to keep it (`OLLAMA_KEEP_ALIVE`, default -1), so a
quiet spot at the booth doesn't cost the next visitor a 20 s reload.

## 5. Demo script

Expected answers are for **Saturday Dec 5** (the agent uses the real date in
California). Numbers come from the loaded data; if they differ, the database
isn't the freshly loaded one. Point at the **evidence cards** every time: every
number links to where it came from.

**Click New chat before #6 (the briefing) and before handing over to a new
visitor.** The app sends the last 4 turns as context; in the Dec 2 rehearsal a
briefing asked after the forecast answers borrowed their "vs last year" wording
(the numbers were right). In a fresh chat it said "vs last week" 3/3.

| # | Ask | Shows | Expect (Dec 5) |
| --- | --- | --- | --- |
| 1 | "Compare this week with last week. What changed?" | Comparison computed in code, not by the model | This week so far $3,801.80 / 109 orders vs $3,949.20 / 119; down $147.40 (−3.7%) |
| 2 | "How busy will next week be?" | ML forecast as a tool | Busiest Sat Dec 12, about 167 portions; quietest Mon Dec 7, about 35 |
| 3 | "What will run short by next Saturday?" | Forecast × recipes × stock, nothing ordered | 4 short: papadum 500 g, chicken breast 4,240 g, onion 2,330 g, basmati rice 1,200 g |
| 4 | "What were our best sellers last week?" | Dish-level sales | Plain Papadum 101 sold; then Pilau Rice 82, Naan 58 |
| 5 | "What is our overtime policy?" | RAG with sources | Over 8 h/day or 40 h/week, 1.5×, approved first; "Sources: Staff Handbook › Overtime" |
| 6 | "Catch me up on today." | Skill (daily briefing), several tools in one run | Today $1,405.55 / 37 orders vs same day last week $1,361.75 / 42 (+3.2%), plus reviews |
| 7 | "Any bad reviews this week?" | Skill (review watch), drafted reply, never posted | Low ratings listed, a draft reply marked "not posted" |
| 8 | "What's the weather?" | Stays in scope | Declines politely |
| 9 | Failure drill: stop the backend tab (Ctrl+C), ask #1 again | Honest failure | "Sales data is unavailable", no numbers; restart the backend, ask again |
| 10 | Camera button → pick `inv01-clean.png` → **Approve** | Model reads, code checks + converts, manager approves, backend writes | Approve card in about 5 s: 5 lines (onion 10,000 g, potato 15,000 g, garlic 2,000 g, ginger 1,500 g, fresh mint 500 g) → "Added to stock" |
| 11 | Camera button → `inv02-packs.png` → **Approve**, then the same photo again → **Approve** | Duplicate protection | First: 5 of 6 lines ready (basmati rice 30,000 g, atta 20,000 g, …); vegetable oil "needs a quantity" because litres can't become grams without a density, so untick it or type grams. Second: "Already in stock", nothing added twice |

**Invoice demo rules:**
- Do #10–#11 **after** #3: they add onion and rice, so "what will run short"
  changes afterwards. That's a good story too ("ask #3 again, onion is no
  longer short"), but only once.
- Copy `agents/evals/invoices/inv01-clean.png` and `inv02-packs.png` to the
  Desktop beforehand. On the laptop the camera button opens a file picker.
- After the first visitor, #10 shows **"Already in stock"**: that's the
  duplicate protection working. To show "Added" again, reset with the backup
  (section 3).
- Don't type a chat question while an invoice is being read. The 9B on the
  M5 does one thing at a time, so the question waits for the read.

Online only: "Find suppliers for basmati rice" (supplier check: stock → web
search → at most 2 pages → up to 3 suppliers with links, never orders).

On Friday's rehearsal (Dec 4) the numbers differ: #1 is $2,396.25 / 72 vs
$2,587.45 / 77 (−7.4%); #6 is $841.05 / 25 vs $977.70 / 28 (−14.0%). The forecast
starts Dec 6, so before Dec 5 ask #3 as "What will run short **next week**?". In the
Dec 2 rehearsal "by Saturday" was answered for Saturday Dec 12 (the forecast
week), which is right but can confuse a visitor.

**Dec 2 rehearsal (all servers on the M1, 9B on the M5):** #1–#11 passed with
numbers checked against the database; the invoice story worked (shortages 4 → 2
after #10–#11); backend-down and M5-down drills passed (cloud fallback answered in
~5 s, labelled; invoices refused instead of going to the cloud). Fixed after it:
markdown tables drawn as tables, two "Revenue change" cards labelled by period,
model kept loaded.

## 6. If something breaks

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| "Unable to connect" in the Assistant | Agent tab stopped, or page opened on `127.0.0.1` | Restart the agent; open `http://localhost:5174` |
| "Assistant unavailable" after ~30 s | Ollama not running or model not loaded | Open the Ollama app, `ollama run qwen3.5:9b ""` to load it, ask again |
| Every answer says data unavailable | Backend stopped or started as the normal app | Restart with the development-app command above |
| Forecast says "out of date" | Machine date after Dec 12 or old `summary.json` | Check the date; rerun the setup script's export |
| Dashboard has no daily chart / top dishes | `VITE_DEMO_SALES_DETAIL` missing | Restart the frontend with the full command |
| Supplier check says web search unavailable | No internet or no `TAVILY_API_KEY` | Expected offline; skip it or join Wi-Fi |
| 429 "busy" | Two requests already running (chat and invoice reads share the limit) | Wait for the answer, ask again |
| A chat answer takes ~15–20 s | It waited behind an invoice read (one model, one request at a time) | Normal; ask after the Approve card appears |
| Invoice: "Not added (HTTP 404)" | Backend is the normal app, not the development app | Restart with the development-app command above |
| Invoice: "Not added", stock ledger not open | Database loaded without the ledger step | From `backend/`: `.venv/bin/python -B -m app.open_takeaway_ledger` (safe to re-run) |
| Invoice shows "Already in stock" when you want "Added" | Someone approved it earlier | Expected; reset from `~/expo-clean.dump` (section 3) |
| Answers say "Answered by … in the cloud" | The 9B can't be reached, so the cloud fallback answered (needs internet) | Fine for the demo; check the Ollama app on the M5. Local is tried again after 60 s |
| M5's model dies, internet available | — | With `CLOUD_FALLBACK=on`, chat keeps working through OpenAI (labelled). Invoice reading stays local, so skip the invoice demo |
| M5 dies completely (the whole machine) | — | M1 backup with the same setup and `CLOUD_FALLBACK=on` (needs internet), or the 3B (single-tool questions only, skills off); backup video |

**Wi-Fi-off rehearsal (Thu/Fri):** Wi-Fi off, start everything per section 3,
run demo script #1–#9, then turn Wi-Fi on and run the supplier check.

## 7. After the expo

Ctrl+C each tab, `brew services stop postgresql@16`, quit Ollama.

## TBD at the team meeting

- Confirm the M5 runs everything (and is ours Fri + Sat), or the M1 + M5 over Wi-Fi.
- Cloud fallback is built (OpenAI, chat only, off by default): on expo day set
  `CLOUD_FALLBACK=on`, `OPENAI_API_KEY` (Ronish's capped key) and `OPENAI_MODEL`
  in the M5's `.env`. Without internet it can't help; the answer is the usual
  "Assistant unavailable".
- Who presents which part; who holds the backup laptop and video.
