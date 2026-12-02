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
   **Dec 6–12** and writes `frontend/public/takeaway/summary.json` (not in Git).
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
Expect **$4,740.55 from 142 orders, Nov 23 – Nov 29**.

## 5. Demo script

Expected answers are for **Saturday Dec 5** (the agent uses the real date in
California). Numbers come from the loaded data; if they differ, the database
isn't the freshly loaded one. Point at the **evidence cards** every time: every
number links to where it came from.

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

Online only: "Find suppliers for basmati rice" (supplier check: stock → web
search → at most 2 pages → up to 3 suppliers with links, never orders).

On Friday's rehearsal (Dec 4) the numbers differ: #1 is $2,396.25 / 72 vs
$2,587.45 / 77 (−7.4%); #6 is $841.05 / 25 vs $977.70 / 28 (−14.0%). The forecast
starts Dec 6, so on Dec 4 don't ask about "Saturday" (Dec 5 isn't in it).

## 6. If something breaks

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| "Unable to connect" in the Assistant | Agent tab stopped, or page opened on `127.0.0.1` | Restart the agent; open `http://localhost:5174` |
| "Assistant unavailable" after ~30 s | Ollama not running or model not loaded | Open the Ollama app, `ollama run qwen3.5:9b ""` to load it, ask again |
| Every answer says data unavailable | Backend stopped or started as the normal app | Restart with the development-app command above |
| Forecast says "out of date" | Machine date after Dec 12 or old `summary.json` | Check the date; rerun the setup script's export |
| Dashboard has no daily chart / top dishes | `VITE_DEMO_SALES_DETAIL` missing | Restart the frontend with the full command |
| Supplier check says web search unavailable | No internet or no `TAVILY_API_KEY` | Expected offline; skip it or join Wi-Fi |
| 429 "busy" | Two questions already running | Wait for the answer, ask again |
| M5 dies completely | — | **TBD**: M1 backup with the 3B (single-tool questions only, skills off) or cloud fallback once built; backup video |

**Wi-Fi-off rehearsal (Thu/Fri):** Wi-Fi off, start everything per section 3,
run demo script #1–#9, then turn Wi-Fi on and run the supplier check.

## 7. After the expo

Ctrl+C each tab, `brew services stop postgresql@16`, quit Ollama.

## TBD at the team meeting

- Confirm the M5 runs everything (and is ours Fri + Sat), or the M1 + M5 over Wi-Fi.
- Cloud fallback: provider and key (being built now).
- Invoice reading: the 9B passed the invoice test (30/30 on sample images, about
  5 s each). The feature itself (photo upload → reading → manager approves → stock
  updated) still needs building on all three layers; in the demo only if it's done
  by the freeze.
- Who presents which part; who holds the backup laptop and video.
