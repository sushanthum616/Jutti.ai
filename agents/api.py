"""HTTP entry point for the manager agent.

POST /api/v1/agent/query          one JSON answer when the run is finished
POST /api/v1/agent/query/stream   the same run as live NDJSON events (agents/streaming.py)
POST /api/v1/agent/invoices/read   invoice photo -> proposal (agents/invoices/routes.py)
POST /api/v1/agent/invoices/apply  approved lines -> stock receipts

Run from the repository root:
    python -m uvicorn agents.api:build_app --factory --host 127.0.0.1 --port 8001
"""

import itertools
import json
import logging
import os
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Protocol
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.errors import GraphRecursionError
from pydantic import AnyHttpUrl, TypeAdapter, ValidationError

from .evidence import build_evidence
from .files.routes import router as file_router
from .files.store import FILES
from .invoices.routes import router as invoice_router
from .llm.failover import answered_by
from .llm.provider import get_vision_model
from .manager_graph import EMPTY_RESPONSE_FALLBACK, build_manager_graph
from .schemas.assistant import AssistantResponse, QueryRequest, Turn
from .streaming import StreamingGraph, run_steps
from .supplier_cards import build_product_cards

logger = logging.getLogger(__name__)

QUERY_PATH = "/api/v1/agent/query"
STREAM_PATH = "/api/v1/agent/query/stream"
STREAM_MEDIA_TYPE = "application/x-ndjson"
# Stops proxies and browsers from holding events back until the run ends.
STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
# Each manager -> tools round uses 2 steps, plus 1 for the final answer. 16 allows
# 7 rounds of tool calls. The longest skill, supplier-check, can need 6 when the
# model reads pages one at a time (load_skill -> stock -> web_search -> page ->
# page -> a 3rd page, refused), so 16 leaves one round of slack and still stops a
# model that keeps calling tools forever. (12 cut off live supplier runs.)
RECURSION_LIMIT = 16
# Each query holds a server thread while the model runs, and a local model
# answers one question at a time anyway. Extra requests are turned away fast
# instead of piling up behind it.
MAX_CONCURRENT_QUERIES = 2
UNAVAILABLE_DETAIL = "The assistant is unavailable right now. Please try again."
# Hit when a question makes the model look things up again and again (live QA
# 2026-12-03: "How much did we waste this month?" checked ingredients one by one).
TOO_MANY_STEPS_DETAIL = (
    "That question needed too many lookups at once. Try one item or a shorter period, "
    "for example: How much rice did we waste this month?"
)
BUSY_DETAIL = "The assistant is busy with other questions. Please try again in a moment."
FILE_GONE_DETAIL = "The attached file has expired. Please attach it again."
CORS_ERROR = "CORS_ALLOWED_ORIGINS must be a JSON array of explicit http(s) origins"


class Graph(StreamingGraph, Protocol):
    def invoke(self, state: dict, config: dict | None = None) -> dict: ...


def parse_allowed_origins(raw: str | None) -> list[str]:
    """CORS_ALLOWED_ORIGINS, validated like the backend's (backend/app/core/config.py):
    a JSON array of bare http(s) origins, with no wildcards, paths, or credentials."""
    if not raw:
        return []
    try:
        origins = TypeAdapter(list[AnyHttpUrl]).validate_json(raw)
    except ValidationError as exc:
        raise ValueError(CORS_ERROR) from exc
    for origin in origins:
        if (
            "*" in (origin.host or "")
            or origin.username is not None
            or origin.password is not None
            or origin.path not in {None, "/"}
            or origin.query is not None
            or origin.fragment is not None
        ):
            raise ValueError(CORS_ERROR)
    return [str(origin).rstrip("/") for origin in origins]


def get_graph(request: Request) -> Graph:
    return request.app.state.graph


def get_query_slots(request: Request) -> threading.BoundedSemaphore:
    return request.app.state.query_slots


def answer_text(messages: list[BaseMessage]) -> str:
    """The final AI message's text, or a fixed fallback; never a raw object repr."""
    final = messages[-1] if messages else None
    if not isinstance(final, AIMessage):
        return EMPTY_RESPONSE_FALLBACK
    content = final.content
    if isinstance(content, list):
        content = "".join(
            block if isinstance(block, str) else str(block.get("text", ""))
            for block in content
            if isinstance(block, (str, dict))
        )
    return content.strip() if isinstance(content, str) and content.strip() else EMPTY_RESPONSE_FALLBACK


def build_response(messages: list[BaseMessage], run_id: str) -> AssistantResponse:
    answer = answer_text(messages)
    return AssistantResponse(
        run_id=run_id,
        answer=answer,
        generated_at=datetime.now(timezone.utc).isoformat(),
        evidence=build_evidence(messages),
        answered_by=answered_by(messages),
        products=build_product_cards(answer, messages),
    )


def history_messages(history: Sequence[Turn]) -> list[BaseMessage]:
    """Earlier turns as plain messages, oldest first. The server keeps no state:
    a request without history is a fresh conversation."""
    messages: list[BaseMessage] = []
    for turn in history:
        messages += [HumanMessage(content=turn.question), AIMessage(content=turn.answer)]
    return messages


def file_state(file_id: str | None) -> dict:
    """Graph state for an attached spreadsheet; 410 if it is no longer stored."""
    if file_id is None:
        return {}
    if FILES.get(file_id) is None:
        raise HTTPException(status_code=410, detail=FILE_GONE_DETAIL)
    return {"attached_file": file_id}


def answer_question(
    graph: Graph, question: str, run_id: str, history: Sequence[Turn] = (), extra_state: dict | None = None
) -> AssistantResponse:
    result = graph.invoke(
        {"messages": [*history_messages(history), HumanMessage(content=question)], **(extra_state or {})},
        config={"recursion_limit": RECURSION_LIMIT},
    )
    return build_response(result["messages"], run_id)


def _line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


def _failure_detail(exc: Exception) -> str:
    return TOO_MANY_STEPS_DETAIL if isinstance(exc, GraphRecursionError) else UNAVAILABLE_DETAIL


def _log_failure(run_id: str, exc: Exception) -> None:
    if isinstance(exc, GraphRecursionError):
        logger.warning("Agent run %s hit the tool-call limit", run_id)
        return
    # Class name only at error level: tracebacks can echo the question.
    logger.error("Agent run %s failed (%s)", run_id, type(exc).__name__)
    logger.debug("Agent run %s failure details", run_id, exc_info=True)


def stream_question(
    graph: Graph,
    question: str,
    run_id: str,
    release: Callable[[], None],
    history: Sequence[Turn] = (),
    extra_state: dict | None = None,
) -> Iterator[str]:
    """NDJSON lines for one run. Releases the query slot however the stream ends,
    including when the client disconnects and the generator is closed."""
    started = time.perf_counter()
    try:
        yield _line({"type": "run_started", "run_id": run_id})
        transcript: list[BaseMessage] = history_messages(history)
        try:
            for event in run_steps(graph, question, run_id, {"recursion_limit": RECURSION_LIMIT}, transcript,
                                   extra_state):
                yield _line(event)
            response = build_response(transcript, run_id)
        except Exception as exc:  # model or graph failure; never leak internals
            _log_failure(run_id, exc)
            yield _line({"type": "error", "run_id": run_id, "detail": _failure_detail(exc)})
            return
        logger.info(
            "Agent run %s streamed in %.2fs with %d evidence items",
            run_id,
            time.perf_counter() - started,
            len(response.evidence),
        )
        yield _line({"type": "answer", "run_id": run_id, "response": response.model_dump()})
    finally:
        release()


def create_app(
    graph: Graph | None = None,
    allowed_origins: list[str] | None = None,
    max_concurrent_queries: int = MAX_CONCURRENT_QUERIES,
    vision_model: BaseChatModel | None = None,
    http_client: httpx.Client | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.graph = graph if graph is not None else build_manager_graph()
        app.state.query_slots = threading.BoundedSemaphore(max_concurrent_queries)
        app.state.vision_model = vision_model if vision_model is not None else get_vision_model()
        # None = each backend call opens its own client (agents/tools/backend.py).
        app.state.http_client = http_client
        yield

    app = FastAPI(title="RestroPilot Agent API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins or [],
        allow_methods=["POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )
    app.include_router(invoice_router)
    app.include_router(file_router)

    # A sync endpoint on purpose: graph.invoke blocks on the model, and FastAPI
    # runs sync endpoints in a worker thread so the event loop stays free.
    @app.post(QUERY_PATH, response_model=AssistantResponse)
    def query(
        body: QueryRequest,
        agent: Graph = Depends(get_graph),
        slots: threading.BoundedSemaphore = Depends(get_query_slots),
    ) -> AssistantResponse:
        extra_state = file_state(body.file_id)
        if not slots.acquire(blocking=False):
            logger.warning("Agent query rejected: all %d slots busy", max_concurrent_queries)
            raise HTTPException(status_code=429, detail=BUSY_DETAIL)
        run_id = str(uuid4())
        started = time.perf_counter()
        try:
            response = answer_question(agent, body.question, run_id, body.history, extra_state)
        except Exception as exc:  # model or graph failure; never leak internals
            _log_failure(run_id, exc)
            raise HTTPException(status_code=503, detail=_failure_detail(exc)) from exc
        finally:
            slots.release()
        logger.info(
            "Agent run %s answered in %.2fs with %d evidence items",
            run_id,
            time.perf_counter() - started,
            len(response.evidence),
        )
        return response

    @app.post(STREAM_PATH)
    def query_stream(
        body: QueryRequest,
        agent: Graph = Depends(get_graph),
        slots: threading.BoundedSemaphore = Depends(get_query_slots),
    ) -> StreamingResponse:
        # Busy is a real 429 before any event, so the page can treat it like /query.
        extra_state = file_state(body.file_id)
        if not slots.acquire(blocking=False):
            logger.warning("Agent stream rejected: all %d slots busy", max_concurrent_queries)
            raise HTTPException(status_code=429, detail=BUSY_DETAIL)
        lines = stream_question(agent, body.question, str(uuid4()), slots.release, body.history, extra_state)
        # Start the generator now: once it is inside its try block, closing it
        # (normal end, error or disconnect) always runs the finally that frees the slot.
        first = next(lines)
        return StreamingResponse(
            itertools.chain([first], lines), media_type=STREAM_MEDIA_TYPE, headers=STREAM_HEADERS
        )

    return app


def build_app() -> FastAPI:
    """Factory for uvicorn: loads the root .env, then builds the real agent."""
    load_dotenv()
    # uvicorn configures only its own loggers; without this the agent's run logs vanish.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
    return create_app(allowed_origins=parse_allowed_origins(os.environ.get("CORS_ALLOWED_ORIGINS")))
