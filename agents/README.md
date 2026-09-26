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
