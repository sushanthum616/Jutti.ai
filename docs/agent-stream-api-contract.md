# Agent streaming API contract

Status: implemented in `agents/api.py` and `agents/streaming.py`. Owner: Ronish (agent).
Consumer: the Assistant chat (frontend). The existing `POST /api/v1/agent/query` is
unchanged; this endpoint runs the same agent and returns the same final answer,
plus live progress while it works.

## Endpoint

```
POST {VITE_AGENT_BASE_URL}/agent/query/stream
Content-Type: application/json

{
  "question": "And how much of it did we waste last month?",
  "history": [
    {"question": "How much rice do we have?", "answer": "You have 5,000 grams of rice."}
  ]
}
```

The request body is identical to `/agent/query`:

| Field | Required | Rules |
| --- | --- | --- |
| `question` | yes | 1–2,000 characters after trimming |
| `history` | no (default `[]`) | Earlier turns of **this chat**, oldest first, at most **4**. Each turn is exactly `{question, answer}`: `question` 1–2,000 characters, `answer` 1–4,000 characters (trimmed). No other fields. |
| `file_id` | no | The chat's attached spreadsheet: the id from `POST /agent/files` (a UUID). While it is set, the agent may calculate from that file (`analyze_file`). |

The agent keeps no conversation state: `history` is what makes follow-ups such as
"and how much of it…" work, and a new chat sends `[]`. Only text is sent back; earlier
tool results are not, so evidence and "Sources:" always come from the current run.
The page sends the last 4 turns and cuts longer answers to 4,000 characters
(`chatHistory` in `frontend/src/features/assistant/stream.ts`).

Development target: `http://127.0.0.1:8001/api/v1`, with the page's exact origin
listed in the agent's `CORS_ALLOWED_ORIGINS`.

## Errors before the stream starts

These are ordinary HTTP errors, exactly like `/agent/query`:

| Status | When | Body |
| --- | --- | --- |
| 422 | Empty or too-long question, more than 4 history turns, a bad turn, or extra fields | FastAPI validation error |
| 429 | The agent is already answering its maximum number of questions | `{"detail": "The assistant is busy with other questions. Please try again in a moment."}` |
| 410 | `file_id` is not stored any more (2 hours passed, or the agent restarted) | `{"detail": "The attached file has expired. Please attach it again."}` The page removes the attachment. |

## Response: a stream of events

`200`, `Content-Type: application/x-ndjson`: one JSON object per line, sent as
it happens. Every event has `type` and `run_id`.

| `type` | Extra fields | Meaning |
| --- | --- | --- |
| `run_started` | none | The run has begun. Always first. |
| `step_started` | `step_id`, `tool`, `label`, `role` | The model chose a tool. `label` is display text, e.g. `"Checking sales for Jan 15, 2026"`. `role` is `orchestrator`, `inventory` or `analyst`: the specialist toolkit the tool belongs to (`agents/streaming.py::TOOL_ROLES`). |
| `step_finished` | `step_id`, `tool`, `status` | That tool returned. `status`: `done`, `unavailable` (backend/data down) or `invalid_request`. |
| `answer` | `response` | The final answer. `response` has exactly the `/agent/query` shape: `run_id`, `answer`, `generated_at`, `evidence[]`, `recommendation`, `answered_by`, `products`. Always last on success. |
| `error` | `detail` | The run failed (model down, timeout, tool-call limit). Always last on failure; no `answer` follows. `detail` is a safe, fixed message. |

Example (real run, qwen2.5:3b on an M1):

```json
{"type": "run_started", "run_id": "8c1e…"}
{"type": "step_started", "run_id": "8c1e…", "step_id": "ed86…", "tool": "get_sales_for_dates", "label": "Checking sales for Jan 15, 2026", "role": "analyst"}
{"type": "step_started", "run_id": "8c1e…", "step_id": "5bd9…", "tool": "get_stock_levels", "label": "Checking tomato stock", "role": "inventory"}
{"type": "step_finished", "run_id": "8c1e…", "step_id": "ed86…", "tool": "get_sales_for_dates", "status": "done"}
{"type": "step_finished", "run_id": "8c1e…", "step_id": "5bd9…", "tool": "get_stock_levels", "status": "done"}
{"type": "answer", "run_id": "8c1e…", "response": {"run_id": "8c1e…", "answer": "On January 15, 2026, …", "generated_at": "…", "evidence": [ … ], "recommendation": null, "answered_by": {"location": "local", "model": "qwen3.5:9b"}}}
```

## Rules the UI can rely on

- Order: `run_started`, then zero or more steps, then exactly one `answer` **or** one `error`.
- One question can start several steps at once (two `step_started` before any
  `step_finished`). Match `step_finished` to its step by `step_id`.
- Labels and roles are written by agent code from the tool and its arguments, never by the
  model. Roles are presentation of one agent's toolkits (one model loop), not separate
  agents; an unknown tool is `orchestrator`. They describe what is being checked, not results: never show a label as a fact.
- There is no event while the model is thinking (before the first step, and
  between the last `step_finished` and `answer`). Show a neutral "Thinking…" state
  whenever no step is running.
- The answer text arrives **whole**, after the agent's checks have run (sources
  appended, raw data or code replaced). The page may animate it word by word,
  but it is final text and never changes afterwards.
- Evidence cards are the same objects as `/agent/query` and keep the same href rules.
- A dropped connection (no `answer`/`error` line before the stream ends) should be
  shown like a network failure, keeping the question so the manager can retry.

## Reading the stream (TypeScript sketch)

```ts
const res = await fetch(`${agentBaseUrl}/agent/query/stream`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ question, history }), // history: this chat's last turns
  signal, // AbortController: cancelling closes the stream
});
if (!res.ok || !res.body) throw await toApiError(res); // 422 / 429 as today

const reader = res.body.getReader();
const decoder = new TextDecoder();
let buffer = "";
for (;;) {
  const { value, done } = await reader.read();
  if (done) break;
  buffer += decoder.decode(value, { stream: true });
  let newline: number;
  while ((newline = buffer.indexOf("\n")) >= 0) {
    const event = JSON.parse(buffer.slice(0, newline)); // validate with a zod schema
    buffer = buffer.slice(newline + 1);
    onEvent(event);
  }
}
```

`EventSource` cannot send a POST body, so read the stream with `fetch` as above.

## Server behaviour

- Same agent, limits and timeouts as `/agent/query` (tool-call limit, per-model-call
  timeout, concurrency slots).
- Cancelling or closing the page frees the agent's slot once the current model or
  tool call returns; the run is not continued in the background.
- No authentication yet: the agent serves the one restaurant in its server
  configuration (see #88). Do not present answers as scoped to a signed-in account.

## `products` (supplier search)

Optional list, at most 3, present when the answer used the web tools; older agents omit it.
Each item: `{supplier, title, url, price, image_url}`. Built in code
(`agents/supplier_cards.py`), never by the model:

- a card exists only for a link this question's `web_search` or `fetch_page` returned;
- `price` is the page's own wording (e.g. `"$27.11/Bag"`), and only when that amount
  appears in the text the tools returned for that link; otherwise `null` ("Price not listed");
- `image_url` (https only, or `null`) is chosen by code: the image next to that price on
  the page, an image whose alt text names the product, the page's preview image, or a
  search image hosted by the same store.

The page opens `url` in a new tab and loads photos with `referrerpolicy="no-referrer"`.

## Spreadsheet uploads: `POST /agent/files`

Body: `{"name": "expenses.csv", "content": "<base64>"}`. CSV or Excel (`.xlsx`, first
sheet, saved values only; formulas are never run), at most 2 MB, 20,000 rows, 50 columns,
with a header row. Reply: `{"file_id", "name", "rows", "columns": [...]}`. A file it
can't use is a 422 with a `detail` to show the manager ("Only CSV and Excel (.xlsx)
files can be read.", "The file needs a header row and at least one row of data.").

Files are kept in the agent's memory only (2 hours, newest 20), never written to disk or
sent to the backend. Numbers from a file come back as evidence items with `href: ""`
(no app page to open); the page shows them as "Your attached file".

## `answered_by`

Which model wrote the reply: `{"location": "local" | "cloud", "model": "<name>", "reason": "skill" | "fallback" | null}`.
`cloud` appears only when `CLOUD_FALLBACK=on` and either:
- `reason: "skill"`: the question loaded a skill marked `model: cloud` in its
  SKILL.md (multi-step work the local model struggles with). The local model still
  makes the first decision (which skill to load); the cloud model runs the steps.
- `reason: "fallback"`: the local model couldn't be reached (connection refused,
  unreachable, timeout, or an Ollama error such as a missing model).

Either way the cloud model gets the same tools and rules. After
a local failure the local model is skipped for 60 seconds. `null` when no model
ran (e.g. a code request refused before the model). Older agents omit the field.

