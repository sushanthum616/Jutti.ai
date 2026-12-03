# Manager agent (Ollama + LangGraph)

The manager assistant behind the frontend's Assistant page. A local LLM
(`qwen3.5:9b` on the team's M5, through Ollama) decides which tool to call; tools
fetch facts from the backend API, the forecast export or the policy documents;
the answer uses only what the tools return, and evidence cards are built in code.

It runs as an HTTP service (`agents/api.py`, with a streaming endpoint the
Assistant page uses) and as a command-line runner for quick testing
(`agents/main.py`). See [Choosing a model](#choosing-a-model) for the 3B vs 9B setup.

## Tools

| Tool | Use for | Backend endpoint |
| --- | --- | --- |
| `get_sales_for_period(period)` | Relative ranges: `today`, `yesterday`, `this_week`, `last_week`, `last_7_days`, `this_month`, `last_month` | `GET /api/v1/restaurants/{id}/dashboard/summary` ([contract](../docs/dashboard-summary-api-contract.md)) |
| `get_sales_for_dates(first_day, last_day)` | Specific calendar dates (`YYYY-MM-DD`, both days included) | same |
| `compare_sales(period)` | A period vs its like-for-like earlier period (yesterday vs the same weekday last week, this week so far vs the same days last week, …), with order, revenue and % change computed in Python | same, called twice |
| `get_top_dishes(period)` | Best-selling dishes for a named period, top 5 by units sold (see [Top dishes](#top-dishes)) | `GET /api/v1/restaurants/{id}/sales/items` (development app only, [contract](../docs/demo-item-sales-contract.md)) |
| `get_stock_levels(ingredient=None)` | Stock on hand, for one ingredient (forgiving match: "tomatoes" finds "Tomato") or all | `GET /api/v1/restaurants/{id}/ingredients` + `GET .../inventory` ([ingredients](../docs/ingredient-api-contract.md), [inventory](../docs/inventory-api-contract.md)) |
| `get_ingredient_waste(ingredient, first_day, last_day)` | Recorded waste for one ingredient on specific dates (gross, before corrections) | `GET .../ingredients` to resolve the ID, then `GET /api/v1/restaurants/{id}/ingredients/{ingredient_id}/inventory/waste` ([contract](../docs/inventory-waste-report-api-contract.md), [handoff](../docs/inventory-audit-handoff.md)) |
| `search_restaurant_docs(query)` | Restaurant rules and procedures: overtime, breaks, opening/closing, food safety, cash, stock receiving, guest feedback | None: local policy documents in `agents/knowledge/` (see [Policy search (RAG)](#policy-search-rag)) |
| `get_reviews(days=7, max_rating=None)` | Recent guest reviews, newest first, with average and low-rating count | None: **sample** reviews in `agents/data/sample_reviews.json`, labelled as sample in every result |
| `check_forecast_shortages(last_day=None)` | What will run short if the demand forecast comes true, through a day (default: end of the forecast) (see [Forecast shortages](#forecast-shortages)) | The exported v3 forecast, then `POST /api/v1/restaurants/{id}/inventory/shortages/preview` |
| `get_demand_forecast()` | How busy each coming day will be: predicted portions of the forecast dishes per day vs the same weekday a week earlier, busiest/quietest day (see [Demand forecast](#demand-forecast)) | None: the exported v3 forecast (`frontend/public/takeaway/summary.json`); the restaurant record via `GET /api/v1/restaurants/{id}` |
| `web_search(query)` | Skill-only (supplier-check): public web search, 5 results with title, link and a short snippet, labelled untrusted | None: Tavily `POST /search` (see [Web tools](#web-tools-supplier-check)) |
| `fetch_page(url)` | Skill-only (supplier-check): the text of one page from this question's search results or a link the manager gave, cut to 5,000 characters | None: Tavily `POST /extract` |
| `load_skill(name)` | Fetches a skill's step-by-step instructions (see [Skills](#skills)) | None: `agents/skills/<name>/SKILL.md` |

The sales tools return completed-order count and sales revenue. The stock tool
joins saved balances with ingredient names and units; ingredients with no saved
balance are listed separately (`without_balance`), because a missing balance is
not zero stock. Shared HTTP handling lives in `agents/tools/backend.py`.

The waste tool resolves the ingredient by name inside the configured
restaurant and never guesses: an unknown name is "not recorded", and a name
matching several ingredients asks which one. Quantities must arrive as exact
four-place decimal strings (`agents/schemas/waste.py`). Without a stock ledger
(`ledger_unavailable`) waste is "can't be reported", never zero; reversed
entries are reported alongside the gross figure, never subtracted; a ledger
discrepancy is a warning. The backend's exact `404 Ingredient not found.` is
explained as such; any other 404 claims nothing (`not_found` in `get_json`).

- **Dates are computed in Python, not by the model** (`agents/tools/periods.py`):
  all ranges are inclusive, weeks start on Monday, and "today" is the
  restaurant's local date (`RESTROPILOT_TIMEZONE`). The model only picks a period name.
- **Two tools instead of one with optional arguments**, so the model can't send
  a period and explicit dates in the same call.
- Responses are validated with Pydantic (`agents/schemas/`) and must match the
  request (same restaurant, and for sales the same dates). If the backend is unreachable, returns an
  error, sends malformed or mismatched data, or the configuration is invalid,
  the tool returns an explicit `data_unavailable` result instead of numbers,
  and the agent says so. Failures are logged by error type only.
- Restaurant scope comes from configuration, never from the model.

## Setup

From the repository root:

```sh
source .venv/bin/activate
python -m pip install -r agents/requirements-dev.txt
```

Requires Ollama running with the configured model and the backend API running
against a migrated, seeded database (the takeaway demo history,
backend/SEEDING.md). The agent's sales, stock and waste reads use routes that
only the backend's development app serves:

```sh
cd backend
.venv/bin/python -m uvicorn --factory app.main:create_legacy_development_app --host 127.0.0.1 --port 8000
```

Copy the agent settings from `.env.example` into your root `.env`.

### Choosing a model

| Setup | `OLLAMA_BASE_URL` | `OLLAMA_MODEL` | `AGENT_SKILLS` | Use for |
| --- | --- | --- | --- | --- |
| Demo / evaluation | the M5, e.g. `http://192.168.12.174:11434` | `qwen3.5:9b` | `on` | Everything, including skills (daily briefing, review watch, supplier check) |
| Low-RAM laptop (8 GB) | `http://localhost:11434` | `qwen2.5:3b` | `off` | Single-tool questions only; the 3B cannot follow skills and listing them hurts its routing |

To share the M5's Ollama on the local network: quit the Ollama app, run
`OLLAMA_HOST=0.0.0.0:11434 ollama serve` (plus `caffeinate -d` so it stays
awake), and check `curl http://<m5-ip>:11434/api/version` from the other
machine. Trusted Wi-Fi only: it has no authentication.

## Run

```sh
python -m agents.main
```

Run it as a module from the repository root; running `agents/main.py` directly
breaks the package's relative imports. Each answer prints the tool calls it made,
so every number can be traced to a backend response.

With the takeaway history loaded (backend/SEEDING.md) and restaurant 1, ask about
December 5, 2026 (24 completed orders, $720.65) or "What will run short by Saturday?".

## HTTP API (for the frontend assistant)

```sh
python -m uvicorn agents.api:build_app --factory --host 127.0.0.1 --port 8001
```

`POST /api/v1/agent/query` with `{"question": "..."}` returns the shape the
frontend's Assistant page expects (`frontend/src/types/contracts.ts`,
`assistantSchema`):

```json
{
  "run_id": "68981f8c-...",
  "answer": "Total sales on December 5, 2026 were $720.65 USD, with 24 completed orders.",
  "generated_at": "2026-10-06T23:23:56+00:00",
  "evidence": [
    {"tool": "get_sales_for_dates", "label": "Completed orders · Dec 5, 2026", "value": "24", "href": "/dashboard/live"},
    {"tool": "get_sales_for_dates", "label": "Sales revenue · Dec 5, 2026", "value": "$720.65", "href": "/dashboard/live"}
  ],
  "recommendation": null
}
```

- **Evidence is built in Python from the tool results**, not written by the
  model, so every card traces back to a backend response. Sales results become
  order-count and revenue cards (linking to `/dashboard/live`); stock results become one
  card per ingredient, up to 10 (linking to `/inventory/live`); waste results become
  gross-waste, entry-count and stock-ledger cards (same link). Failed tool calls
  produce no evidence.
- Each request is a new one-question conversation (the frontend sends no
  conversation id). Tool loops are capped (`RECURSION_LIMIT`).
- Questions are trimmed and limited to 2,000 characters (the Assistant page's
  limit); unknown fields such as `restaurant_id` are rejected (422). Restaurant
  scope comes from config.
- At most 2 questions run at once (`MAX_CONCURRENT_QUERIES`); extra requests
  get `429` immediately instead of queuing behind the model. Each model call
  times out after 30s (`MODEL_TIMEOUT_SECONDS`).
- Every run is logged with its `run_id`, duration and evidence count.
- If the model or the graph fails, the response is `503` with a generic
  message; the error class is logged, never returned.
- **Live progress:** `POST /api/v1/agent/query/stream` runs the same agent and
  sends NDJSON events as they happen: `run_started`, `step_started` (a code-written
  label such as "Checking sales for Jan 15, 2026"), `step_finished` (`done` /
  `unavailable` / `invalid_request`), then one `answer` (the `/query` shape above)
  or one `error`. The answer is sent whole, after the guards run, so the page never
  shows text that is later replaced. Busy (`429`) and invalid input (`422`) fail
  before the stream starts; a disconnect frees the slot. Full contract:
  [`docs/agent-stream-api-contract.md`](../docs/agent-stream-api-contract.md).
- Browser access needs `CORS_ALLOWED_ORIGINS` in the root `.env` (same JSON
  array format and validation as the backend). Origins match exactly, so list
  the one in your browser's address bar, e.g.
  `["http://localhost:5173", "http://127.0.0.1:5173"]`.
- The frontend uses `VITE_AGENT_BASE_URL=http://localhost:8001/api/v1` for
  questions. Normal backend reads stay on `VITE_API_BASE_URL` at port 8000.
  Set `VITE_AGENT_MODE=api` while retaining `VITE_DATA_MODE=demo` for unfinished
  analytics. The Assistant never falls back to scripted answers after API failure.
- Browser questions have a 90-second deadline and can be cancelled; the backend
  read client retains its 15-second deadline. Cancelling the browser request does
  not guarantee cancellation of the synchronous server graph.
- Dashboard selection does not change the server-configured restaurant. Confirm
  `RESTROPILOT_RESTAURANT_ID`, `RESTROPILOT_TIMEZONE`, and the selected dashboard
  restaurant match. The response currently has no structured restaurant/date
  context: evidence links open the live dashboard, but dates must be entered there.
  See [the paired verification handoff](../docs/agent-dashboard-frontend-handoff.md).
- **Not deployment-ready yet:** no authentication (run it on `127.0.0.1`
  only), no per-client rate limiting, and FastAPI's `/docs` is enabled for
  local testing.

## Skills

A skill is a short playbook for a multi-step job, in `agents/skills/<name>/SKILL.md`:

```markdown
---
name: review-watch
description: Guest reviews. Summarize recent reviews, flag bad ones, and draft replies for the manager to approve.
---
1. Call get_reviews. ...
```

- **Progressive disclosure:** only each skill's name and description go into the
  system prompt (`skill_index()`). When a request matches, the model calls
  `load_skill(name)` and receives the numbered steps, so the prompt stays short as
  skills are added. Adding a skill is adding a folder; no code change.
- Steps name the exact tools to call, which also narrows the model's choices on
  small models.
- Malformed skill files (no front matter, name not matching the folder, missing
  description or steps) raise at load time.
- **daily-briefing**: compares yesterday and this week so far with last week
  (`compare_sales`), adds new reviews of 3 stars or lower, and ends with a
  suggested next step, in at most 6 lines. It also unlocks `get_reviews`. Any
  dollar amount in the briefing must be one the tools returned (skill eval check
  "money only from tools").
- **review-watch** (first skill): reads recent reviews, lists each review rated 3
  stars or lower, checks policy for allergy/refund/wait-time complaints
  (`agents/knowledge/guest-feedback.md`), and drafts a reply per bad review marked
  "Draft reply (not posted)". The agent has no posting tool: the manager decides
  and posts. Drafts never offer refunds, discounts or free food.
- A skill run needs several tool rounds, so `RECURSION_LIMIT` is 16 (7 rounds; supplier-check can need 6 when it reads pages one at a time).

**Expo-week notes (2026-12-02):**
- *daily-briefing* now names both comparisons itself ("vs the same day last week",
  "vs the same days last week"): the 9B once wrote "vs last year's same day" with the
  right numbers. The skill eval checks for "last year" and includes the demo question
  "Catch me up on today."; 9/9 runs pass (`2026-12-02-qwen3.5-9b-briefing-wording-*.json`).
- A skill marked `model: cloud` (review-watch) **runs on the local model when the cloud
  can't be reached** (`openai.APIConnectionError`, network errors) instead of failing:
  the expo Wi-Fi is unknown. Other cloud errors still raise.

### Skill evaluation

```sh
python -m agents.evals.skill_eval --repeats 3 --output agents/evals/results/<name>.json
```

Runs whole conversations with tools executed (no backend needed for
review-watch) and grades the transcript with plain rules: skill loaded, reviews
read, every bad reviewer named and given a draft, policy searched when a review
mentions an allergy, no claim of posting, no discounts or freebies. A control
question checks that unrelated requests do not load the skill. `routing_eval.py`
still grades the first decision (review questions: `load_skill` or `get_reviews`).

Results (4 scenarios × 3 runs; routing: 38 questions × 3):

| Run | Skill eval (full runs passing) | Routing | Result files |
| --- | --- | --- | --- |
| `qwen2.5:3b`, all 7 tools visible | 0/12 (empty replies; `load_skill("overtime")` on a policy question) | not run | `2026-11-24-qwen2.5-3b-review-skill.json` |
| `qwen3.5:9b`, all 7 tools visible | 3/12 (skipped the skill and offered a refund; when it did load the skill, the final answer came back empty) | 113/114 | `…-9b-review-skill.json`, `…-9b-skills-tools.json` |
| `qwen3.5:9b`, skill-only tools + 16k context | **11/12** | **114/114** | `…-9b-review-skill-gated.json`, `…-9b-skills-gated.json` |
| `qwen3.5:9b`, + `compare_sales` and daily-briefing (6 scenarios × 3; 43 questions × 3) | **16/18** (briefing 6/6, reviews 7/9, control 3/3) | **128/129**, held-out 16/16 | `2026-11-25-qwen3.5-9b-briefing-skill.json`, `…-compare-briefing.json` |

Two harness changes made the difference, both in code rather than the prompt:

- **Skills bring their own tools.** A skill's `tools:` line (e.g. `get_reviews`)
  hides those tools until the skill is loaded for the current question
  (`active_tools()` in `manager_graph.py`), so the model cannot skip the skill's
  rules, and every decision has fewer tools to choose from.
- **Context window set explicitly** (`OLLAMA_NUM_CTX`, default 16384). Ollama's
  default silently dropped the start of long skill runs.

Known limitation: policy search returns up to 3 passages above its cutoff, and
weak keyword matches ("wait time policy" also matching "Time off and sick
leave") appear in the Sources line. Keeping only passages near the best score
removed about half of them but lost a correct section on the retrieval eval,
so it was not shipped; embeddings are the planned fix. A full review-watch run
takes about 28 s on the 9B; the streaming endpoint shows each step meanwhile.

## Top dishes

`get_top_dishes(period)` answers "which dish sold the most last month?", "best
sellers this week" and similar questions.

- **One argument:** a named period, the same names as `get_sales_for_period`. The
  dates are worked out in `periods.py` and the restaurant comes from configuration.
- **Source:** the backend's demo item-sales report
  ([`docs/demo-item-sales-contract.md`](../docs/demo-item-sales-contract.md)),
  top 5 by units sold, with range totals. That route exists only in the backend's
  development app (labelled takeaway demo). Elsewhere the tool returns
  `data_unavailable` saying dish-level sales are only in the development-data demo.
- **Computed in code:** the share of revenue and the summary sentence. The evidence
  cards (one per dish plus the range revenue) link to `/dashboard/live`, which shows
  the same table when the frontend's demo setting is on.

## Forecast shortages

`check_forecast_shortages` answers "what will run short by Saturday?", "do we have
enough stock for the coming week?" and "what should we order?".

- **Plan from the forecast**: reads the exported v3 demand forecast
  (`python -m ml.src.export_takeaway_v3`, default
  `frontend/public/takeaway/summary.json`, override with `RESTROPILOT_FORECAST_PATH`).
  For the configured restaurant, each forecast dish's predicted units from the
  first forecast day through `last_day` (default: the end of the forecast, the
  coming Saturday) are summed and rounded up to whole portions.
- **Shortages from the backend**: the plan goes to the existing
  `POST /restaurants/{id}/inventory/shortages/preview`, so needs and shortages use
  current recipes and saved stock exactly like the Shortages page's "Fill from
  forecast". Nothing is reserved, deducted or ordered.
- **Matching**: the restaurant by its exact name (the export lists the demo
  loader's names) and dishes by name on the restaurant's saved menu. Dishes not
  on the menu are reported, never guessed.
- **Limits added in code**: `note_forecast_limits()` appends the forecast's limits
  (research model, replayed data, forecast dishes only, no deliveries assumed) to
  every answer that used it, so a small model can't present it as certain.
- Missing or non-v3 exports, an out-of-date forecast or a restaurant with no
  forecast return `data_unavailable` with the reason.

## Demand forecast

`get_demand_forecast()` answers "how busy will Saturday be?", "which day will be
busiest next week?" and "how much demand should we expect?". It takes no
arguments, so the model never does date math.

- **From the same v3 export** as `check_forecast_shortages`. For each forecast day
  it sums the configured restaurant's forecast dishes: the model's predicted
  portions, and the export's `baseline_prediction`, which is what those dishes
  actually sold on the same weekday one week earlier. So every forecast comes with
  a like-for-like comparison from recorded sales (checked against the database
  for all seven days of the Takeaway R2 demo).
- **Computed in Python** (`agents/tools/demand_tools.py`): rounding, the change in
  percent (left out when nothing sold a week earlier), the busiest and quietest
  day, the busiest day's top 3 dishes, and the summary sentence.
- **Portions, never orders or customers**: the forecast covers the restaurant's
  best-selling dishes only, and the tool description says so.
- **Shared checks** with the shortage tool (`require_current`, `forecast_restaurant`
  in `readiness_tools.py`): same out-of-date rule, same restaurant matching, and
  the same limits text, appended in code to every answer that used either tool.
- **Evidence**: one card per day, e.g. `Forecast · Sat, Dec 12 (week before: 176)` →
  `167 portions`, linking to `/forecast`.
- "How busy will Saturday be, and what should we prepare for?" makes the agent
  call both forecast tools in one run: how busy, then which ingredients run short.

## Web tools (supplier-check)

The **supplier-check** skill finds wholesale suppliers and prices on the public
web: it checks our stock first, calls `web_search`, reads at most 2 pages with
`fetch_page`, lists up to 3 suppliers with links, and ends with "confirm with the
supplier before ordering". It never places or drafts an order. Both tools are
skill-only, so the model can't see the web on an ordinary question.

Setup: a free [Tavily](https://tavily.com) key (1,000 credits a month; a basic
search is 1 credit, 5 page reads are 1 credit) in the root `.env` as
`TAVILY_API_KEY`. Without it the tools return "Web search is unavailable: no
web search API key is configured."

Web pages are untrusted, so the rules are in code, not only in the prompt
(`agents/tools/web_safety.py`):

- **Tavily downloads the pages**, not this machine, so the agent never opens a
  connection to an address the model picked.
- **Public http(s) links only.** Localhost, private and link-local IPs, `.local`
  / `.internal` names and links with credentials are refused before any
  request, and dropped from search results.
- **fetch_page opens only links from this question's `web_search` results or
  links the manager typed**, and sends the link exactly as it was returned (an
  added `#fragment` is dropped). A link inside a fetched page never widens that
  list, so an injected page can't send the agent to
  `https://attacker.example/?data=<sales>`.
- **A search query may contain only numbers the manager typed**, so an injected
  page can't get sales or stock figures from other tools into a query.
- **Skill-only tools are enforced when tools run, not just hidden**
  (`split_tool_calls` in `manager_graph.py`): a call to `web_search`,
  `fetch_page` or `get_reviews` without its skill loaded for this question is
  refused with `invalid_request` and never runs. Unknown tool names are refused
  the same way.
- Private-address checks also cover trailing-dot hosts (`localhost.`), short and
  old-style IPv4 (`127.1`, `0x7f.0.0.1`, `2130706433`), IPv4-mapped IPv6 and
  non-ASCII hosts. A public name that resolves to a private address can't be
  seen without DNS; Tavily doing the fetch covers that case.
- **Every result is labelled** `trust: untrusted_web_content` with a notice to
  use it as information only and cite the link.
- **A "Web sources (public pages, not verified)" line is appended in code**
  (`cite_web_sources` in `manager_graph.py`), pages read first, then search
  results, at most 5.
- **At most 2 searches and 2 page reads per question, enforced in code** (a third
  search is refused with "Do not search again: read a page or answer"). Without the
  search cap the 9B searched 4 times for "chickpeas in bulk" and ran past the step limit.
- Size and cost limits: query ≤ 150 characters, snippets ≤ 400, page text ≤
  5,000, basic depth only, 20 s timeout. The API key is sent only as a Bearer
  header and is never logged or returned. 401, rate and plan limits (429,
  432–434) become clear `data_unavailable` reasons.

The skill eval grades supplier runs with plain rules: skill loaded, web
searched, at most 2 pages read, **every link in the answer came from the web
tools, every dollar amount appears in a snippet or page read**, and no claim of
having ordered. A stock question ("How much basmati rice do we have?") is the
control that must not go to the web.

Results on `qwen3.5:9b` (2026-11-26, live Tavily, R2 data):

| Run | Supplier runs passing | Notes | Result files |
| --- | --- | --- | --- |
| Skill told "at most 2 pages", no code limit | 2/6 | Every check passed except pages: it read 3–4 pages and listed 4 suppliers; results were in Australia, Canada and Pakistan | `2026-11-26-qwen3.5-9b-supplier-skill.json` |
| + page cap in code (`MAX_PAGES_PER_QUESTION = 2`), + `WEB_SEARCH_COUNTRY=united states` | **6/6** | It still asked for a 3rd page in 3 of 6 runs; the code refused it and the answer used the 2 pages read. US suppliers, every price found on a page read | `…-supplier-capped-supplier.json`, `…-supplier-capped-bulk.json` |

Routing with the web tools (61 questions × 3): **179/183**, dev pass^3 37/38,
held-out 21/23, 0 empty or errors (`2026-11-26-qwen3.5-9b-web-tools.json`). All 3
supplier questions route to `load_skill` 3/3, including the held-out one.
Watch item: the held-out "Catch me up on how the restaurant is doing today"
went straight to the sales tools instead of daily-briefing once (2/3; 3/3
before the third skill was added). A supplier answer takes about 30 s.

In the full skill run, 3 review/briefing runs failed only on M5 network
timeouts (`ConnectTimeout`/`ReadTimeout`); the other review and briefing runs
passed (12/12).

### Product cards with photos (supplier answers)

Under a supplier answer the Assistant draws up to 3 cards: photo, product, store,
price and a link that opens the store's page. The model writes its usual text
answer; `agents/supplier_cards.py` builds the cards **in code** from that answer
plus what the web tools returned:

- **Card** only for a link this question's `web_search` or `fetch_page`
  returned. An invented link gets no card.
- **Price** only when the same amount appears in the text the tools returned for
  that link (page read or search snippet). The card shows the store's own
  wording (`$27.11/Bag`); a price the model got wrong is dropped and the card
  says "Price not listed".
- **Photo** picked by code, never by the model: the image that sits just before
  that price on the page (listing pages put each product's photo before its
  text), else an image whose alt text names the product, else the page's preview
  image, else a search image hosted by the same store. https only, no logos,
  icons or SVGs. The image lists ride along as the tool messages' **artifacts**
  (`response_format="content_and_artifact"`), so the model never sees them and
  they cost no context.

The page loads photos with `referrerpolicy="no-referrer"` and falls back to an
icon if one fails. Tavily returns images at no extra credit (`include_images`).
The skill eval adds two checks to supplier runs: "product cards shown" and "a
card has a photo".

Results on `qwen3.5:9b` (2026-12-02, live Tavily, skill eval with the two card checks):

| Question × 3 | Passing | Cards | Result file |
| --- | --- | --- | --- |
| "Find a wholesale supplier for basmati rice." | 3/3 | 3 cards each run, 2 with photo **and** price (e.g. BoxNCase $14.48, Webstaurant $49.40/Bag) | `2026-12-02-qwen3.5-9b-supplier-cards-basmati.json` |
| "Where can we buy chickpeas in bulk, and what do they cost?" | 3/3 | 2–3 cards, photos on all but one, prices on 4 of 8 (e.g. Nutsite $28.60) | `2026-12-02-qwen3.5-9b-supplier-cards-chickpeas.json` |

Prices on cards went from 1 of ~17 to **10 of 17** after three changes made because
cards kept saying "Price not listed" on an iPhone test: (1) **searches ask for prices
in code** (`with_price_word`: "wholesale basmati rice supplier" found 0 of 5 priced
results, quote-only B2B sites; with "price", 3 of 5), (2) **results that show a price
come first**, (3) **long pages keep their start plus the text around each price**
instead of only the first 5,000 characters (BoxNCase's price sat at character 10,500).
Per-month/year prices (subscriptions) are never shown as a product price. Some
products are simply not priced publicly (bulk cooking oil: 0 of 5 even with "price"),
so "Price not listed" stays the honest answer there.

Live in the browser: "What does basmati rice cost at WebstaurantStore?" → 3 cards,
Royal Basmati 40 lb **$49.40/Bag**, 20 lb **$25.72/Bag**, Sella 20 lb **$27.11/Bag**,
each with the store's photo, matching the store's page. Phones get one compact row
per card.

Bugs found while testing live, each fixed with a test: a price on the line under the
link was missed (each supplier's whole block is read now); one store with several
numbered products produced no cards (numbered items are checked against the pages);
"$27.11/Bag ($0.08/Ounce)" matched $0.08 on another page (the first stated price wins);
a link written as `**Name (https://…)**` was read with the `)**` attached
(`links_in_text` now peels markdown, which also fixes the "Web sources" line).
**Smoke test after #218 (2026-12-02 evening)** found the demo question "What does basmati
rice cost at WebstaurantStore?" failing: an empty reply 3 runs in a row. Captured raw: the
9B generated 225 tokens on its last step and Ollama returned no text and no tool call (its
parser drops a tool call it can't read). Two fixes:
- **A blank reply after tool results is retried once with tools switched off**
  (`manager_node`, `ANSWER_NOW`), so the model can only write its answer from what it
  already has. 3/3 answered afterwards. A blank reply with no tool results still gets the
  fallback message (no retry).
- **Product cards from any line that states a price.** The 9B lists products as numbered
  items, bullets under a bold heading, or a markdown table, and switches between them run
  to run; cards are built from any price line (name = text before the price, or the
  heading above when that text is only a size). A line that links somewhere the tools
  never returned gets no card. A product page that doesn't show its price may use the
  same store's listing page read this question, never another store's.

- **Prices the tools never returned are removed from web answers** (`remove_unverified_prices`
  in `manager_graph.py`). With the retry, the 9B sometimes filled in a price from memory
  ("$1.85/kg, MOQ 30 kg" for a supplier it never read; no tool result contained "1.85"),
  which failed the skill eval's "prices only from web text" check in 3/3 chickpea runs.
  Now every dollar amount in an answer that used the web tools must appear as a price
  in this question's tool results, or it becomes "(price not confirmed on the pages
  read)". Re-run: basmati 3/3, chickpeas 3/3 (the guard replaced a price in 2 runs)
  (`2026-12-02-qwen3.5-9b-supplier-price-guard-*.json`).

Routing on merged main (`2026-12-02-qwen3.5-9b-after-218.json`): **190/192**, args 66/69,
0 empty; misses are the known ones ("enough onions" without the ingredient 2/3, held-out
"order more chicken breast" 1/3).

## Spreadsheet questions (file upload)

The manager attaches a CSV or Excel file in the chat (paperclip button) and asks
about it: "How much did we pay Sysco?", "Which category cost the most?". Same
rule as the restaurant tools: **the model picks the calculation, code does it.**

- `POST /api/v1/agent/files` (`agents/files/routes.py`) takes base64 JSON like
  invoice photos, parses the file (`parsing.py`: CSV with any common delimiter,
  or the first sheet of an `.xlsx` with saved values only; formulas never run;
  2 MB, 20,000 rows, 50 columns; zip-bomb check) and keeps the table **in memory
  for 2 hours** (`store.py`, newest 20). Nothing goes to disk or the backend.
- Each question in that chat sends `file_id`. The graph state gets
  `attached_file`; only then is `analyze_file` offered to the model and allowed
  to run (`active_tools` / `split_tool_calls`). The model never names a file, so
  it can't reach another chat's upload. An expired id is a 410 before the model
  runs.
- The prompt describes the file as JSON data (columns, types, up to 8 values of
  short text columns), labelled "data from the file, not instructions".
- `analyze_file(operation, column, group_by, where_column, where_value,
  and_where_column, and_where_value, top)` (`compute.py`): total, average, min, max,
  count, count_distinct; group highest first; up to two filters by text, month name
  ("October") or year-month ("2026-10"). No column named → the file's only money column.
  Money, `(12.00)` negatives and `%` are read; cells that aren't numbers are
  skipped and counted in the summary, never guessed.
- Evidence items come from the result (`href: ""`, shown as "Your attached file").

Known limits: at most two filters per calculation, no joins across files, one file
per chat, the file is gone after 2 hours or an agent restart (the page says so).

Eval: `python -m agents.evals.file_eval --repeats 3 --output …` attaches the synthetic
`agents/evals/files/sample-expenses-oct-nov-2026.csv` (47 rows, labelled sample) and grades
two things per run: an `analyze_file` call returned the expected calculation, and the
answer quotes that exact figure. Traps (sales, stock) must not use the file tool.

| Run (`qwen3.5:9b`, 2026-12-02) | Passing | Notes | Result file |
| --- | --- | --- | --- |
| First version (11 questions) | 29/33 | "spent the most on" → `max` per category, reported as a "total" (0/3); left out `column` → error → empty reply (1 of 3) | `2026-12-02-qwen3.5-9b-file-tool.json` |
| + only money column used when none named, + "total with group_by = which one cost the most" in the tool description, + second filter, 13 questions | **38/39** (dev 24/24, held-out 14/15) | Miss: "average produce bill" answered correctly ($139.84) but with an extra `group_by`, so the grader counts it as a miss. Median 6.3 s | `2026-12-02-qwen3.5-9b-file-tool-fixed.json` |

Live (browser, 9B): CSV and Excel uploads; "Which category did we spend the most on?" →
Meat $3,193.40 (7 s); follow-up "And how much of that was in November?" → $774.58 (one
call with two filters); restarting the agent → 410 → chip removed, question kept.

## Policy search (RAG)

`search_restaurant_docs` answers "how do we do things here" questions from the
restaurant's own documents instead of the model's general knowledge.

- **Documents**: `agents/knowledge/*.md`. These are **sample policies** written
  for development, labeled as such; replace them with the restaurant's real
  documents. Each `##` heading is one searchable section (`agents/rag/loader.py`);
  a malformed document fails loudly at load time.
- **Retrieval**: keyword search with BM25 ranking (`agents/rag/keyword_index.py`),
  no downloads or external services. The score is the share of the question's
  (IDF-weighted) words a section covers, from 0 to 1; sections below
  `KEYWORD_MIN_SCORE` (0.3) are not quoted. The tool asks for the top 3.
- **Not covered is an answer**: when no section passes the cutoff, the tool says
  no policy covers the question, so the model has nothing to invent from.
- **Citations are added in code**: after the model answers, `cite_policy_sources()`
  in `manager_graph.py` appends `Sources: <document> › <section>` from the
  passages the tool actually returned. The model can neither invent a citation
  nor drop one.
- **Swappable index**: the tool depends only on the `PolicyIndex` interface
  (`agents/rag/index.py`), so a vector index (embeddings + a vector store) can
  replace or join keyword search without changing the tool. Compare any
  replacement with the retrieval evaluation below before switching.
- Known limit of keyword search: synonyms ("cooler" vs "fridge temperature")
  are missed. That is the main reason to try embeddings.

### Retrieval evaluation

```sh
python -m agents.evals.retrieval_eval
```

Labeled questions with the section that should answer them, plus off-topic
questions that should return nothing. Reports hit@1, hit@3, how many answerable
questions keep their section at the cutoff, and how many off-topic questions
come back empty. Needs neither Ollama nor the backend. Baseline:
`agents/evals/results/2026-10-30-keyword-bm25-retrieval.json`
(hit@1 14/18, hit@3 18/18, kept at cutoff 17/18, off-topic empty 5/6).
After adding `guest-feedback.md`
(`2026-11-24-keyword-bm25-retrieval-guest-feedback.json`): hit@1 12/18, hit@3
still 18/18. The two new first-place results are related guest-feedback sections
(allergy complaints, refunds in replies) ranked above the expected food-safety
and cash-handling sections, which stay in the top 3. Not tuned.

## Tests

```sh
python -B -m pytest -p no:cacheprovider agents/tests -q
```

Unit tests fake the backend with `httpx.MockTransport`; they need neither the
database nor Ollama, and do not prove live integration.

## Routing evaluation

Measures whether the model picks the right tool (or no tool) with the right
dates, over a fixed set of labeled questions. It needs Ollama but not the
backend: only the model's first decision is graded, and tools are never executed.

```sh
python -m agents.evals.routing_eval --repeats 3
python -m agents.evals.routing_eval --repeats 3 --output agents/evals/results/<name>.json
```

- **pass^k**: the question was answered correctly in all k repeats. This is the
  reliability bar that matters for a manager-facing answer.
- **pass@k**: correct in at least one repeat.
- **dev** questions may be used to guide improvements. **held_out** questions
  must never be tuned against; they show whether an improvement generalizes.
- "Today" is fixed to Saturday 2026-09-26 in America/Los_Angeles, so results
  are comparable across runs and machines.
- Empty replies, malformed tool calls (including tool-call JSON written as
  text), and model errors all count as misses and are reported separately.

Saved runs in `agents/evals/results/` are baselines for before/after comparisons.

Model comparison on the same 34 questions × 3 (5 tools, including policy search):

| Model | Routing | Args | Empty | Dev pass^3 | Held-out pass^3 | Median / decision | Result file |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen2.5:3b` (M1, 8 GB) | 93/102 (91%) | 57/69 | 3 | 17/21 | 10/13 | 1.1 s | `2026-10-30-qwen2.5-3b-docs-tool.json` |
| `qwen3.5:9b` (M5, 24 GB, over LAN) | 100/102 (98%) | 69/69 | 0 | 19/21 | 13/13 | 3.5 s | `2026-11-19-qwen3.5-9b-docs-tool.json` |

The 9B's two misses ("How busy will next Saturday be?", "What did we spend on
ingredients last month?") ask for forecast and cost data the agent has no tool
for yet. Run any model with `OLLAMA_BASE_URL` / `OLLAMA_MODEL`; nothing else changes.

## Invoice delivery (read, approve, add to stock)

The manager photographs a supplier invoice; the agent proposes what to add to
stock; nothing is saved until the manager approves. Contract:
[`docs/invoice-delivery-contract.md`](../docs/invoice-delivery-contract.md).

| Step | Who | Code |
| --- | --- | --- |
| Copy the printed values | Vision model (`get_vision_model()`, thinking off, 90 s timeout), JSON-schema constrained | `invoices/reader.py` |
| Check the invoice's own maths (quantity × price = line total, lines = printed subtotal) | Code | `invoices/checks.py` |
| Match each line to an ingredient: all name words on the line, most specific wins | Code | `invoices/matching.py` |
| Match lines code can't place (yogurt / yoghurt) | Model, may only answer a listed name or "none"; shown as a suggestion | `invoices/matching.py` |
| Convert to grams (kg, lb, oz, pack sizes like "bag 10 kg", "case (6 x 1 kg)"); volumes and counts go to the manager | Code | `invoices/units.py` |
| Approve, edit or remove each line | Manager, on the Approve card | frontend |
| One stock receipt per approved line, idempotency key from supplier + invoice number + line + ingredient (Approve twice or photograph the same invoice again = no double stock) | Code → backend receipt service | `invoices/receipts.py` |

- `POST /api/v1/agent/invoices/read`: base64 PNG/JPEG up to 8 MB, checked
  (size, base64, file signature) before the model runs; ingredients are fetched
  first so a down backend fails fast. Shares the chat's 2 query slots (`429`).
  Unreadable photo → `422` with advice; model failure → generic `503`.
- `POST /api/v1/agent/invoices/apply`: no model involved. Each line must be one of
  the restaurant's gram-stocked ingredients; each result says recorded or why not
  (e.g. stock not opened). Only the backend's exact `Ingredient not found.` 404 is
  reported as a missing ingredient.
- Live on the 10 sample invoices (qwen3.5:9b, R2 ingredients, 2026-12-01): every
  invoice read; **51/54 lines matched to the right ingredient**, 41/54 ready with
  no edits (the rest are volumes/counts the manager fills in, or non-stock items).
  Misses: garam masala, turmeric and chilli powder were left unmatched instead of
  "Curry spice mix", a judgement call the manager makes on the card. About 5–7 s
  per invoice (14 lines: about 15 s).
- Found live: the model sometimes leaves a printed subtotal out. Lines were then
  compared with the amount due, which includes delivery and discounts, raising a
  false warning; the check now only uses a printed subtotal.

## Invoice reading test (go/no-go)

Before building "record a delivery from an invoice photo", this test checks
whether a vision model can copy supplier invoices correctly.

- **Ten made-up invoices** (`agents/evals/invoice_cases.py`), one per difficulty:
  clean, pack units, short-shipped (ordered vs shipped), phone photo, faded,
  handwritten, item codes with tax, 14 lines, discount, narrow receipt. Items are
  the Takeaway R2 ingredients. Totals are computed with Decimal in code, and the
  images (`agents/evals/invoices/*.png`) are drawn from the same data with headless
  Chrome (`python -m agents.evals.invoice_render`), so an image and its answer
  can't disagree.
- **The model returns `InvoiceExtraction`** (`agents/schemas/invoice.py`): printed
  values only. Matching lines to ingredients and converting units are later steps,
  in code.
- **Graded in code**: invoice number, date, amount due, and each product line
  (description matched loosely; quantity, unit price and line total exactly; unit
  when printed). Also reported: whether an arithmetic check (quantity × price =
  line total, lines = subtotal) would have flagged each imperfect reading for the
  manager to correct.
- **Go** if at least 90% of lines are fully correct and the amount due is right on
  at least 9 of 10 invoices. Every reading would still be shown to the manager for
  approval before anything is saved.

```sh
OLLAMA_BASE_URL=http://<m5-ip>:11434 OLLAMA_MODEL=qwen3.5:9b \
  python -m agents.evals.invoice_eval --output agents/evals/results/<date>-qwen3.5-9b-invoices.json
```

Result on `qwen3.5:9b` (M5, thinking off, 2026-12-01, 10 invoices × 3): **30/30
perfect**, 162/162 lines, all numbers, dates and totals right, median 4.9 s per
invoice (14-line invoice about 12 s) → **go** on these samples
(`agents/evals/results/2026-12-01-qwen3.5-9b-invoices.json`). Caveat: the images
are clean renders, including the "photo" and "handwritten" ones. Real phone photos
of paper invoices (glare, folds, real handwriting) are harder; add some before
relying on this number.
