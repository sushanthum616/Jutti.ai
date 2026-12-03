# Expo runbook (Sat Dec 5, 2026) — DRAFT

How to set up, start, check and demo JUTTI.AI / RestroPilot on expo day, and
what to do when something breaks. Owner: Ronish (AI layer). Draft for the
team meeting; items marked **TBD** need a team decision.

## 1. What runs where

**Main plan (decided Dec 2): one machine, the M5, runs everything.** Expo Wi-Fi is
unknown, so nothing on the main demo path depends on the network. The M5's `.env`
holds Ronish's own OpenAI and Tavily keys, **rotated after the expo**. **Backup plan: the M1 runs the app with the M5's model
over a phone hotspot** (section 6a). The M1 is also the slide machine.

| Process | Port | Start from | Needs internet |
| --- | --- | --- | --- |
| PostgreSQL 16 | 5432 | `brew services start postgresql@16` | No |
| Ollama + `qwen3.5:9b` | 11434 | Ollama app | No |
| Backend (development app) | 8000 | `backend/.venv` | No |
| Agent API | 8001 | root `.venv` | No (except supplier check) |
| Frontend (Vite) | 5174 | `frontend/` | No |

Works fully offline: sales, comparisons, top dishes, stock, waste, forecast,
shortages, policy search (RAG), daily briefing, invoices, **spreadsheet questions**,
review watch (sample reviews; it normally runs on the cloud model and falls back
to the local 9B when there's no internet).
Needs internet: **supplier check** (Tavily web search, with the product photo
cards) and the **cloud model**. Without internet supplier check says
"unavailable"; it never invents results.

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
   CLOUD_FALLBACK=on
   OPENAI_API_KEY=<Ronish's capped key>
   OPENAI_MODEL=gpt-6.1-terra
   ```
   `agents/requirements.txt` includes `openpyxl` (Excel uploads, added Dec 2): if the
   `.venv` was made earlier, run the `pip install -r agents/requirements.txt` line again.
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
PATH=/opt/homebrew/opt/node@24/bin:$PATH VITE_DATA_MODE=demo VITE_API_BASE_URL=http://localhost:8000/api/v1 VITE_AGENT_MODE=api VITE_AGENT_BASE_URL=http://localhost:8001/api/v1 VITE_DEMO_SALES_DETAIL=true npm --prefix frontend run dev -- --port 5174 --strictPort
```

The `PATH=…node@24…` prefix matters on the M5: Node 24 is installed there "keg-only",
so the default `node` is 26. Check with `PATH=/opt/homebrew/opt/node@24/bin:$PATH node --version`
(want v24). On a Mac where Node 24 is already the default the prefix does no harm.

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
visitor.** The app sends the last 4 turns as context, and a spreadsheet stays
attached to its chat. (On Dec 2 the briefing once wrote "vs last year's same day";
the skill now names "the same day last week" itself and the eval checks for it.)

| # | Ask | Shows | Expect (Dec 5) |
| --- | --- | --- | --- |
| 1 | "Compare this week with last week. What changed?" | Comparison computed in code, not by the model | This week so far $3,801.80 / 109 orders vs $3,949.20 / 119; down $147.40 (−3.7%) |
| 2 | "How busy will next week be?" | ML forecast as a tool | Busiest Sat Dec 12, about 167 portions; quietest Mon Dec 7, about 35 |
| 3 | "What will run short by next Saturday?" | Forecast × recipes × stock, nothing ordered | 4 short: papadum 500 g, chicken breast 4,240 g, onion 2,330 g, basmati rice 1,200 g |
| 4 | "What were our best sellers last week?" | Dish-level sales | Plain Papadum 101 sold; then Pilau Rice 82, Naan 58 |
| 5 | "What is our overtime policy?" | RAG with sources | Over 8 h/day or 40 h/week, 1.5×, approved first; "Sources: Staff Handbook › Overtime" |
| 6 | "Catch me up on today." | Skill (daily briefing), several tools in one run | **Yesterday** (Fri Dec 4) $841.05 / 25 orders vs $977.70 / 28 the same day last week (−$136.65, −14.0%); this week so far $3,801.80 / 109 vs $3,949.20 / 119 (−3.7%); Maya, 2 stars (long wait). The briefing covers yesterday + this week, not today |
| 7 | "Any bad reviews this week?" | Skill (review watch), drafted reply, never posted | Low ratings listed, a draft reply marked "not posted" |
| 8 | "What's the weather?" | Stays in scope | Declines politely |
| 9 | Failure drill: stop the backend tab (Ctrl+C), ask #1 again | Honest failure | "Sales data is unavailable", no numbers; restart the backend, ask again |
| 10 | Camera button → pick `inv01-clean.png` → **Approve** | Model reads, code checks + converts, manager approves, backend writes | Approve card in about 5 s: 5 lines (onion 10,000 g, potato 15,000 g, garlic 2,000 g, ginger 1,500 g, fresh mint 500 g) → "Added to stock" |
| 11 | Camera button → `inv02-packs.png` → **Approve**, then the same photo again → **Approve** | Duplicate protection | First: 5 of 6 lines ready (basmati rice 30,000 g, atta 20,000 g, …); vegetable oil "needs a quantity" because litres can't become grams without a density, so untick it or type grams. Second: "Already in stock", nothing added twice |
| 12 | **New chat** → paperclip → `sample-expenses-oct-nov-2026.csv` → "Which category did we spend the most on?" then "And how much of that was in November?" | Owner's own file: the model picks the calculation, code does the maths | Chip "47 rows · 5 columns"; **Meat, $3,193.40**; follow-up **$774.58**; evidence rows say "Your attached file" |
| 13 | **New chat** → "What does basmati rice cost at WebstaurantStore?" (online only) | Supplier check with product cards | About 30 s; up to 3 cards with photo and the store's price, e.g. Royal 20 lb **$25.72/Bag**, 40 lb **$49.40/Bag**; tap a card to open the store page |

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

**Spreadsheet demo (#12):** copy `agents/evals/files/sample-expenses-oct-nov-2026.csv`
to the Desktop beforehand (synthetic, 47 rows; an `.xlsx` works too). The paperclip
shows only on the start screen on a phone. The file stays in the agent's memory for
2 hours; after an agent restart the page says "The attached file has expired" and
keeps the question: attach it again.

**Supplier demo (#13, online only):** stock → web search (at most 2) → at most 2
pages → products with photo cards; never orders. Prices on cards are only ones the
store's page shows; anything else says "Price not listed", and a price in the answer
that no page showed is replaced with "(price not confirmed on the pages read)".
Wholesale suppliers often publish no prices, which is why #13 names a store that
does. If an answer comes back as "I wasn't able to generate an answer", press **Ask
again** (rare since Dec 2).

On Friday's rehearsal (Dec 4) the numbers differ: #1 is $2,396.25 / 72 vs
$2,587.45 / 77 (−7.4%); #6 is yesterday (Dec 3) $504.60 / 17 vs $685.50 / 20
(−26.4%) and the same this-week figures as #1. The forecast
starts Dec 6, so before Dec 5 ask #3 as "What will run short **next week**?". In the
Dec 2 rehearsal "by Saturday" was answered for Saturday Dec 12 (the forecast
week), which is right but can confuse a visitor.

**Dec 2 rehearsal (all servers on the M1, 9B on the M5):** #1–#11 passed with
numbers checked against the database; the invoice story worked (shortages 4 → 2
after #10–#11); backend-down and M5-down drills passed (cloud fallback answered in
~5 s, labelled; invoices refused instead of going to the cloud). Fixed after it:
markdown tables drawn as tables, two "Revenue change" cards labelled by period,
model kept loaded.

**Dec 2 smoke test on merged main (after #218/#219):** #1–#11 all matched; routing
eval 190/192. It found the Webstaurant question failing (empty replies) and the 9B
inventing a supplier price when retried; both fixed in #219 (retry with tools off,
unconfirmed prices replaced). Database restored afterwards.

**Dec 2 test on the M5 itself (Swagat, from `M5_SETUP_BRIEF.md`):** 18/18 checks
passed, including the Wi-Fi-off drill (sales, reviews and spreadsheets answered
locally; supplier search said "unavailable"). The unit-test check needs
`.venv/bin/pip install -r agents/requirements-dev.txt` first (pytest).

**Questions visitors may ask (have the answer ready):**
- *"+333% next Wednesday?"* (forecast, #2): last Wednesday (Nov 25) was unusually quiet
  (8 orders), so a normal Wednesday looks like a big jump. The percentage is right.
- *All supplier cards show the same photo:* WebstaurantStore uses the same Royal
  Basmati bag image across its Royal rice listing; the cards link to that listing page,
  where the prices come from.
- *Reviews without internet:* the 9B drafts them instead of the cloud model; slower
  (~30 s) and once misread "quoted at 20 [minutes]" as "$20". With internet (phone
  hotspot) the cloud model answers.

## 6a. Backup plan: M1 runs the app, M5 runs only the model

Use this if the M5 setup misbehaves on the day. This is how the Dec 2 rehearsal and
smoke test ran, and the M1 keeps Ronish's own keys in its `.env`.

1. Put **both Macs on Ronish's phone hotspot**, not the venue Wi-Fi: venue networks
   often block devices from reaching each other ("client isolation"). The hotspot also
   gives supplier search and the cloud model their internet.
2. On the M5: quit the Ollama menu-bar app, then in Terminal
   `OLLAMA_HOST=0.0.0.0:11434 ollama serve` (leave it open) and `caffeinate -dims` in a
   second tab. Get its address: `ipconfig getifaddr en0`.
3. On the M1: `curl -s http://<M5 address>:11434/api/version` must print a version
   (if not: macOS firewall on the M5, or not on the same hotspot).
4. On the M1, start everything as in section 3, but start the agent with
   `OLLAMA_BASE_URL=http://<M5 address>:11434` (the address changes on every network).
5. Same demo script and checks. If the M5 drops off, answers come from the cloud model
   (labelled) and invoices are refused.

## 6. If something breaks

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| "Unable to connect" in the Assistant | Agent tab stopped, or page opened on `127.0.0.1` | Restart the agent; open `http://localhost:5174` |
| "Assistant unavailable" after ~30 s | Ollama not running or model not loaded | Open the Ollama app, `ollama run qwen3.5:9b ""` to load it, ask again |
| Every answer says data unavailable | Backend stopped or started as the normal app | Restart with the development-app command above |
| Forecast says "out of date" | Machine date after Dec 12 or old `summary.json` | Check the date; rerun the setup script's export |
| Dashboard has no daily chart / top dishes | `VITE_DEMO_SALES_DETAIL` missing | Restart the frontend with the full command |
| Supplier check says web search unavailable | No internet or no `TAVILY_API_KEY` | Expected offline; skip it or join Wi-Fi |
| Supplier cards say "Price not listed" | The pages read show no price (wholesale "request a quote" sites) | Expected; use #13's WebstaurantStore question |
| "The attached file has expired" | Agent restarted or 2 hours passed | Attach the file again; the question is kept |
| Paperclip does nothing | Demo mode, or a question is running | Use the live agent; wait for the answer |
| Reviews (#7) answered "by qwen3.5:9b, running locally" | No internet, so the cloud skill ran on the 9B | Fine; drafts are less polished. Join Wi-Fi for the cloud model |
| 429 "busy" | Two requests already running (chat and invoice reads share the limit) | Wait for the answer, ask again |
| A chat answer takes ~15–20 s | It waited behind an invoice read (one model, one request at a time) | Normal; ask after the Approve card appears |
| Invoice: "Not added (HTTP 404)" | Backend is the normal app, not the development app | Restart with the development-app command above |
| Invoice: "Not added", stock ledger not open | Database loaded without the ledger step | From `backend/`: `.venv/bin/python -B -m app.open_takeaway_ledger` (safe to re-run) |
| Invoice shows "Already in stock" when you want "Added" | Someone approved it earlier | Expected; reset from `~/expo-clean.dump` (section 3) |
| Answers say "Answered by … in the cloud" | The 9B can't be reached, so the cloud fallback answered (needs internet) | Fine for the demo; check the Ollama app on the M5. Local is tried again after 60 s |
| M5's model dies, internet available | — | With `CLOUD_FALLBACK=on`, chat keeps working through OpenAI (labelled). Invoice reading stays local, so skip the invoice demo |
| M5 dies completely (the whole machine) | — | M1 backup with the same setup and `CLOUD_FALLBACK=on` (needs internet), or the 3B (single-tool questions only, skills off); backup video |

**Wi-Fi-off rehearsal (Thu/Fri):** Wi-Fi off, start everything per section 3,
run demo script #1–#12 (#7 should say "running locally"), then turn Wi-Fi on and
run #13.

## 7. After the expo

Ctrl+C each tab, `brew services stop postgresql@16`, quit Ollama.

On the M5 (a friend's Mac): delete `~/Desktop/jutti-m5-transfer`, the repo's `.env` and
`~/expo-clean.dump` and `~/expo-before-test.dump`. **Rotate Ronish's OpenAI and Tavily
keys** (create new ones, delete the ones used on the M5) on Dec 6.

## TBD at the team meeting

- Confirm the M5 runs everything (and is ours Fri + Sat), or the M1 + M5 over Wi-Fi.
- Cloud model is built and in the setup above (`CLOUD_FALLBACK=on`): it answers
  review watch (#7) and takes over if the 9B is down. Invoices never go to it.
  Without internet, review watch runs on the 9B and the fallback can't help.
- Who presents which part; who holds the backup laptop and video.
