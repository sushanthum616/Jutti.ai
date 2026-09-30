# Manager agent (Ollama + LangGraph)

A command-line manager assistant. A local LLM decides which tool to call; tools
fetch facts from the backend API; the answer uses only what the tools return.

## Tools

| Tool | Backend endpoint | Returns |
| --- | --- | --- |
| `get_sales_summary(start_date, end_date)` | `GET /api/v1/restaurants/{id}/dashboard/summary` | Completed-order count and sales revenue for an inclusive date range ([contract](../docs/dashboard-summary-api-contract.md)) |

Responses are validated with Pydantic (`agents/schemas/`). If the backend is
unreachable, returns an error, or sends malformed data, the tool returns an
explicit `data_unavailable` result instead of numbers, and the agent says so.
Restaurant scope comes from configuration, never from the model.

## Setup

From the repository root:

```sh
source .venv/bin/activate
python -m pip install -r agents/requirements-dev.txt
```

Requires Ollama running with the configured model (`ollama pull qwen2.5:3b`) and
the backend API running against a migrated, seeded database. Copy the agent
settings from `.env.example` into your root `.env`.

## Run

```sh
python -m agents.main
```

Run it as a module from the repository root; running `agents/main.py` directly
breaks the package's relative imports. Each answer prints the tool calls it made,
so every number can be traced to a backend response.

With the synthetic seed, ask about January 15, 2026 (1 completed order, $27.00).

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
