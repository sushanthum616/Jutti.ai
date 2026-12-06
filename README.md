<div align="center">

<img src="frontend/public/favicon.svg" width="72" alt="JUTTI.AI logo">

# JUTTI.AI

### Your POS shows the numbers. JUTTI.AI tells you why they moved.

Ask about sales, stock, waste, forecasts or house policy in plain English.<br>
A local LLM picks the right lookup, your own data supplies every number,<br>
and every answer links to its source.

[![Agent tests](https://github.com/sushanthum616/Jutti.ai/actions/workflows/agents.yml/badge.svg)](https://github.com/sushanthum616/Jutti.ai/actions/workflows/agents.yml)
[![Backend](https://github.com/sushanthum616/Jutti.ai/actions/workflows/backend.yml/badge.svg)](https://github.com/sushanthum616/Jutti.ai/actions/workflows/backend.yml)
[![Frontend](https://github.com/sushanthum616/Jutti.ai/actions/workflows/frontend.yml/badge.svg)](https://github.com/sushanthum616/Jutti.ai/actions/workflows/frontend.yml)
[![ML](https://github.com/sushanthum616/Jutti.ai/actions/workflows/ml.yml/badge.svg)](https://github.com/sushanthum616/Jutti.ai/actions/workflows/ml.yml)

![Local LLM](https://img.shields.io/badge/LLM-qwen3.5%3A9b%20on%20Ollama-111114)
![LangGraph](https://img.shields.io/badge/agent-LangGraph-111114)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![React](https://img.shields.io/badge/UI-React%2019%20%2B%20TypeScript-1f6feb)
![PostgreSQL](https://img.shields.io/badge/DB-PostgreSQL%2016-336791)

**SFBU Computer Science capstone · Fall 2026 · Expo: December 5, 2026**

<img src="docs/assets/readme/landing.jpg" alt="JUTTI.AI landing page: Your POS shows the numbers. JUTTI.AI tells you what to reorder." width="100%">

</div>

### 🎬 The 30-second launch video

https://github.com/user-attachments/assets/0a933e61-2c28-4e2c-828a-c8503b3e3246

<sub>Recorded from the real app: the answer and the invoice reading come from the local qwen3.5:9b; waiting time is sped up.</sub>

---

## The problem

Restaurant managers already have the data: it sits in the POS, supplier invoices,
spreadsheets and the policy binder in the back office. What they don't have is time.
"Will we run out of onions before Saturday?" or "Why were sales down this week?" can
take twenty minutes of digging between shifts.

General chatbots don't help, because they don't know your restaurant, so they guess.
A guessed number in a business tool is worse than no number.

## What JUTTI.AI does

| Ask in plain English | Get a sourced answer |
|---|---|
| *"Compare this week with last week. What changed?"* | Orders, revenue and the change, with every figure backed by an evidence card |
| *"What will run short by Saturday?"* | The ML demand forecast × recipes − saved stock = the ingredients that run short, and by how much |
| *"What is our overtime policy?"* | The answer from your own handbook, cited: *Sources: Staff Handbook › Overtime* |
| 📷 *Photo of a supplier invoice* | Lines read, matched to your ingredients, converted to grams, price changes flagged, **added to stock only after you approve** |
| *"Find basmati rice prices at Restaurant Depot"* | Supplier product cards (photo, store, price, link) built from real search results. It never orders. |
| 📎 *A spreadsheet of expenses* | Totals and breakdowns calculated in code, not guessed by the model |
| *"Catch me up on today."* | A morning briefing: yesterday vs. the same day last week, the week so far, stock risks, reviews |

<table>
<tr>
<td width="50%"><img src="docs/assets/readme/chat-compare.jpg" alt="Assistant comparing this week with last week, with an evidence panel"><br><sub><b>Every number has a receipt.</b> The evidence panel is built by code from the tool results; the model can't add or edit a card.</sub></td>
<td width="50%"><img src="docs/assets/readme/invoice-approve.jpg" alt="Invoice approval card with matched lines, grams and price alerts"><br><sub><b>Snap an invoice → approve → stock updates.</b> Units become grams in code, prices are compared with the cost on file, and nothing is saved until the manager approves.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/assets/readme/dashboard.jpg" alt="Live dashboard with completed orders, revenue and net sales chart"><br><sub><b>Live dashboard.</b> The same backend numbers the agent reads, so the chat and the dashboard always agree.</sub></td>
<td width="50%"><img src="docs/assets/readme/chat-policy.jpg" alt="Assistant answering the overtime policy question with a cited source"><br><sub><b>Policy answers with citations (RAG).</b> Retrieved from the restaurant's own documents, not from the model's memory.</sub></td>
</tr>
</table>

<p align="center">
<img src="docs/assets/readme/phone-chat.jpg" width="280" alt="JUTTI.AI chat on an iPhone"><br>
<sub>Built for the manager on the floor: the same agent on a phone, including the invoice camera.</sub>
</p>

## Why it's different

- **🧾 Receipts, not guesses.** The model chooses *which* lookup to run; Python tools fetch the facts
  from the backend; code builds the evidence cards and source lines. The model is never the source
  of a number.
- **🏠 Runs locally.** The main model (Qwen 3.5 9B) runs on a laptop in the building through Ollama,
  with no per-question fee, and it keeps working offline. A cloud model is used only where our evals
  showed a real gap (drafting review replies) or as a labelled backup, and every answer shows
  *"Answered by …"*.
- **✋ Read freely, write only with approval.** The only write is an invoice delivery into stock,
  behind an Approve button, with idempotent keys so a double-click or a second photo adds nothing.
  It can't order, pay or post.
- **📏 Measured, not vibes.** Labelled evals run after every prompt or tool change, and the result
  files are committed as evidence.

## Skills: multi-step jobs as plain Markdown

Some questions need a recipe, not a single lookup. A morning briefing compares two periods and then
checks reviews; a supplier search checks stock, searches the web, reads pages and summarises. Each
recipe is a **skill**: one `SKILL.md` file in [`agents/skills/`](agents/skills) that anyone on the
team can read and edit, no Python needed.

```markdown
---
name: supplier-check
description: Supplier search. Find wholesale suppliers and prices for an ingredient on the public web (for example at Restaurant Depot), with links.
tools: web_search, fetch_page
---
1. If the ingredient is one the restaurant stocks, call get_stock_levels with that ingredient first.
2. Call web_search with a short query that asks for prices, such as "basmati rice bulk price".
3. Call fetch_page on at most 2 of the most relevant links from the results...
```

**How the agent uses them (progressive disclosure):**

1. The system prompt lists only each skill's **name and one-line description**, so the prompt stays
   short. That matters a lot for a 9B model.
2. When a question matches, the model calls **`load_skill`** and only then reads the full steps.
3. The skill's `tools:` line **unlocks extra tools** for that question only. `web_search`,
   `fetch_page` and `get_reviews` are invisible until a skill that lists them is loaded, and the
   graph **enforces this at run time**: a hidden tool call is refused even if the model invents it.
4. An optional `model: cloud` line routes that skill to the cloud model (see below).

| Skill | What it does | Unlocks | Model |
|---|---|---|---|
| `daily-briefing` | Yesterday and this week vs. last week, plus new bad reviews, in six short lines | `get_reviews` | local 9B |
| `supplier-check` | Stock check → up to 2 web searches → up to 2 pages → up to 3 suppliers as product cards; never orders | `web_search`, `fetch_page` | local 9B |
| `review-watch` | Summarises recent reviews, looks up the matching policy, drafts replies marked *"not posted"* | `get_reviews` | **cloud** |

Adding skills took the 9B from **3 / 12 to 11 / 12** on the multi-step eval, with tool routing
unchanged (114 / 114). The skill eval fails any answer whose money amounts don't appear in a tool
result.

## Model routing: local first, cloud only where it's measured

The default is the **local model** (Qwen 3.5 9B on Ollama). The cloud model is used in exactly two
cases, and the UI labels every answer with the model that wrote it:

| When | Model | Why |
|---|---|---|
| Every normal question | **Local 9B** | Private, free per question, works offline. Routing 181 / 183 vs. the cloud's 173 / 183 in a same-day comparison (the cloud model made extra parallel calls) |
| A skill marked `model: cloud` (review replies) | **Cloud** | The eval showed a real gap: the 9B wrote acceptable replies 3 / 6 times, the cloud 6 / 6 |
| The local model can't be reached | **Cloud backup** | `ModelFailover` switches on a connection error or timeout, skips the local model for 60 s, then tries it again; the answer shows an amber "cloud" label |
| Invoice photos | **Local only** | Supplier invoices never go to the cloud; if the local model is down, reading is refused |

The rule behind the table: **route by measured need, not by habit.** The cloud model is better at
writing, the local model is better at tool routing in our setup, and the evals decide which wins
where. If the cloud is unreachable too, review-watch falls back to the local 9B, so the skill still
answers.

## Architecture

```mermaid
flowchart LR
    M(["🧑‍🍳 Manager<br/>desktop or phone"]) --> UI["React 19 + TypeScript<br/>JUTTI.AI UI"]
    UI -- "NDJSON stream<br/>steps + answer" --> API["Agent API<br/>FastAPI :8001"]
    UI -- "dashboard reads" --> BE
    API --> G{{"LangGraph<br/>manager agent"}}
    G <--> LLM["Ollama<br/>qwen3.5:9b (local)"]
    G -. "labelled backup /<br/>review replies" .-> CL["Cloud model"]
    G --> T["Tools<br/>sales · compare · top dishes<br/>stock · waste · forecast<br/>shortages · policy search<br/>skills · web · files · invoices"]
    T --> BE["Backend API<br/>FastAPI :8000"]
    BE --> DB[("PostgreSQL 16")]
    T --> ML["ML demand forecast<br/>(exported per dish)"]
    T --> RAG["Policy docs<br/>BM25 retrieval"]
    T -. "skill-only,<br/>guarded" .-> WEB["Web search"]
```

### The life of one question

```mermaid
sequenceDiagram
    participant Mgr as Manager
    participant Guard as Code guards
    participant LLM as qwen3.5:9b
    participant Tool as compare_sales tool
    participant BE as Backend + PostgreSQL
    Mgr->>Guard: "Compare this week with last week"
    Guard->>LLM: passes (not a code or "which AI" question)
    LLM->>Tool: call compare_sales (no dates: Python does the date math)
    Tool->>BE: two inclusive date ranges
    BE-->>Tool: orders + revenue (validated by Pydantic)
    Tool-->>LLM: facts + a summary line
    LLM-->>Guard: answer text
    Guard-->>Mgr: checked answer + evidence cards + "Answered by qwen3.5:9b"
```

## Results

All numbers are from committed eval runs on the expo model, **qwen3.5:9b**, running locally
(see [`agents/evals/results/`](agents/evals/results)).

| What we measure | Result | How |
|---|---|---|
| Tool routing (right tool, right arguments) | **189 / 192** · held-out 23 / 24 | 64 labelled questions × 3 runs, graded on the first tool decision ([result](agents/evals/results/2026-12-03-qwen3.5-9b-one-restaurant-rule.json)) |
| Multi-step skills (briefing, reviews, suppliers) | **26 / 27** | Every money amount in the answer must appear in a tool result |
| Invoice reading (10 sample invoices) | **10 / 10 perfect, 54 / 54 lines** | Re-run by a teammate on the expo machine |
| Spreadsheet questions | **38 / 39** | Calculations run in code; the model only picks them |
| Policy retrieval | **hit@3 18 / 18** | BM25 over sectioned policy docs |
| Live expo-style QA | **demo script 10 / 10** | 59 visitor questions answered on the expo machine and checked against the backend |
| Small vs. bigger local model | 3B: 93 / 102 → **9B: 100 / 102** | Same routing eval; the data picked the model |

**Tests:** 917 agent unit tests · 785 frontend unit tests + Playwright end-to-end tests (desktop and
iPhone, with axe accessibility checks) · the backend suite on real PostgreSQL · ML tests. All four
run in CI on every pull request.

**Latency (9B):** about 3 s per tool decision; a normal answer takes 4–10 s; a full briefing takes 15–30 s.
Tool steps stream to the UI as they happen.

## Guardrails

Guardrails live in **code**, not just in the prompt. A prompt is a request; code is a guarantee,
and small models get worse when prompts get longer.

| Stage | Guard |
|---|---|
| Input | 2,000-character limit, strict request schema, a code-request guard, a fixed honest answer to "which AI are you / is my data sent to the cloud?" |
| Planning | Dates resolved in Python (inclusive, Monday weeks, future dates refused); the agent names the one restaurant it has data for |
| Running | Skill-only tools enforced at run time; at most 8 calls per tool, 2 web searches and 2 pages per question; a recursion limit; then a forced answer without tools |
| Web | Public http(s) only (SSRF checks incl. `127.1` / hex IPs); fetch only search results or links the manager typed; page text labelled untrusted |
| Output | Raw JSON and code blocks replaced, prices no tool returned removed, bare error codes explained, sources appended by code |
| Actions | Nothing written without Approve; idempotent receipt keys; no ordering, payments or posting; review replies are drafts |
| Service | 2 questions at a time (then 429), 30 s model timeout (503), local → cloud failover with a 60 s cooldown, labelled |

## Tech stack

| Layer | Built with |
|---|---|
| AI agent | LangGraph · LangChain tools · Ollama (`qwen3.5:9b`) · Pydantic output contracts · streaming FastAPI service |
| Retrieval | Sectioned Markdown policy docs · BM25 keyword index behind a swappable `PolicyIndex` interface |
| Web tools | Tavily search · custom SSRF and allowlist checks |
| Frontend | React 19 · TypeScript · Vite · custom JUTTI.AI frosted-glass design system · Playwright · axe |
| Backend | FastAPI · SQLAlchemy · Alembic · PostgreSQL 16 · Cognito-ready auth |
| ML | Demand forecasting on real takeaway order history, exported per dish for the agent |
| CI | GitHub Actions: agent, backend (PostgreSQL), frontend, ML |

## Team

| | Role | Owns |
|---|---|---|
| **Ronish Shrestha** ([@ronish645](https://github.com/ronish645)) | AI application engineer · UI/UX designer | The JUTTI.AI product design (design system, desktop and phone screens, motion); the whole agent layer: local LLM setup, LangGraph agent, tools, RAG, skills, guardrails, evals, streaming API, cloud failover; invoice-to-stock end to end |
| **Samir** ([@sameerkhadka00](https://github.com/sameerkhadka00)) | Frontend engineer | Building the JUTTI.AI design in React: landing, dashboard, inventory, orders and assistant pages |
| **Sushant** ([@sushanthum616](https://github.com/sushanthum616)) | Backend engineer | FastAPI services, PostgreSQL schema and migrations, inventory ledger, authentication, CI |
| **Swagat** ([@Swagaat](https://github.com/Swagaat)) | ML engineer | Demand forecasting, the takeaway demo dataset, backend demo routes, expo-machine setup and QA |

**Advisor:** Prof. Ahmed Banafa, San Francisco Bay University.

## Run it locally

You need Python 3.10+ (agent) and 3.12 (backend), Node 24, PostgreSQL 16 and
[Ollama](https://ollama.com) with `qwen3.5:9b` (or a smaller model for development).

```sh
# 1. Backend: the development app with the demo routes (from the repo root)
backend/.venv/bin/python -m uvicorn --factory app.main:create_legacy_development_app \
  --app-dir backend --host 127.0.0.1 --port 8000

# 2. Agent API
.venv/bin/python -m uvicorn agents.api:build_app --factory --host 127.0.0.1 --port 8001

# 3. Frontend, pointed at both
VITE_DATA_MODE=demo VITE_AGENT_MODE=api VITE_DEMO_SALES_DETAIL=true \
VITE_API_BASE_URL=http://localhost:8000/api/v1 \
VITE_AGENT_BASE_URL=http://localhost:8001/api/v1 \
npm --prefix frontend run dev -- --port 5174
```

The frontend also runs on its own with built-in demo data (`cd frontend && npm ci && npm run dev`).
The full step-by-step setup, the demo script and what to do when something fails are in the
**[expo runbook](docs/expo-runbook.md)**. The agent's configuration, tools and evals are in
**[agents/README.md](agents/README.md)**.

> **Note:** the development backend serves demo routes without sign-in, and the agent is not
> authenticated yet. Run both on localhost only. See
> [authenticated read pilot](docs/authenticated-read-pilot.md) for the signed-in path.

## Repository map

```text
agents/      LangGraph agent: tools, skills, RAG, invoices, guardrails, evals, streaming API
backend/     FastAPI + SQLAlchemy + Alembic: restaurants, orders, menu, recipes, inventory ledger
frontend/    React 19 + TypeScript: JUTTI.AI landing, dashboard, inventory, assistant
ml/          Demand forecasting on the takeaway order history
docs/        API contracts, design notes, runbooks, handoffs
scripts/     Demo-data setup
```

## Honest limits

- **Demo data.** The data is a real takeaway restaurant's historical orders, re-dated to end this
  week and labelled as demo data. A POS connection (Toast) for a partner restaurant is pending.
- **One restaurant per agent.** Signed-in, per-restaurant tool calls are designed but not built yet.
- **Real paper invoices are harder** than our sample set: about 3 in 4 lines were read correctly on
  real photos. That's why every reading is checked in code and approved by a person.
- **No long-term memory.** A chat remembers its last 4 turns and is lost on reload.
- **The landing page shows three agents.** The code is one LangGraph agent with three specialist
  toolkits; we kept one agent because the evals didn't need more.

## What's next

POS integration · signed-in, per-restaurant tool boundary · restaurant profile and manager memory ·
embeddings and hybrid search for policy docs · a hosted version with an in-store box for the local model.

## Project guides

- [Agent guide](agents/README.md) · [Stream API contract](docs/agent-stream-api-contract.md) · [Invoice delivery contract](docs/invoice-delivery-contract.md)
- [Expo runbook](docs/expo-runbook.md) · [Frontend setup](frontend/README.md) · [ML guide](ml/README.md)
- [Database operations](docs/database-operations.md) · [Database schema](docs/database-schema.md) · [Core data model](docs/core-data-model.md)
- [Takeaway dataset](docs/ml-takeaway-dataset.md) · [Authenticated read pilot](docs/authenticated-read-pilot.md)

## License

© 2026 Ronish Shrestha, Sushant Humagain, Samir Khadka and Swagat Neupane. All rights reserved.

This repository is public so others can read and learn from it, as a portfolio and educational showcase. No license is granted to copy, modify, distribute or use this code or its design in other projects without the authors' written permission.

---

<div align="center">
<sub>Built by a four-person team at San Francisco Bay University · Fall 2026</sub>
</div>
