"""Invoice-reading test: can a vision model copy supplier invoices correctly?

Go/no-go for the "record a delivery from an invoice photo" feature. Each sample
invoice image (invoice_cases.py, drawn by invoice_render.py) goes to the model,
which must return the printed values as InvoiceExtraction. Code grades the
reading against the true values; no model grades another model.

    OLLAMA_BASE_URL=http://<m5-ip>:11434 OLLAMA_MODEL=qwen3.5:9b \\
      python -m agents.evals.invoice_eval --output agents/evals/results/<date>-qwen3.5-9b-invoices.json

Options: --repeats N, --only <invoice id or style>, --think on|off (default off),
--timeout seconds per invoice (default 180; vision is slower than text).

Graded per invoice: invoice number, date, amount due, and every product line
(description matched loosely; quantity, unit price and line total exactly; unit
when printed). Also reported: whether the arithmetic check (code, after the
model) would have flagged each imperfect reading for the manager to fix.
"""

import argparse
import base64
import difflib
import json
import os
import re
import statistics
import time
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from ..llm.ollama_provider import context_window
from ..schemas.invoice import InvoiceExtraction, InvoiceLine
from .invoice_cases import INVOICES, Invoice
from .invoice_render import IMAGES_DIR

# A reading line counts as the same item when descriptions are at least this similar.
MATCH_THRESHOLD = 0.6
# Go: at least this share of all lines fully correct, and the amount due right on
# at least this share of invoices. A wrong reading is still shown to the manager
# for approval before anything is saved, so the bar is "mostly right", not perfect.
GO_LINE_ACCURACY = 0.9
GO_TOTALS_SHARE = 0.9
# Arithmetic tolerance: invoices round each line to the cent.
CENT = Decimal("0.01")
DEFAULT_TIMEOUT_SECONDS = 180.0

SYSTEM_PROMPT = """You read photos of supplier invoices for a restaurant. Copy what is printed; never guess.
- lines: one entry per product line, in printed order. Delivery charges, discounts and taxes are not lines.
- quantity: the quantity delivered or shipped, not the quantity ordered.
- unit: as printed (for example kg, lb, case, bag 10 kg); "" if no unit is printed.
- unit_price, line_total, subtotal, tax, total: plain numbers, no $ sign or commas.
- invoice_date: YYYY-MM-DD.
- subtotal, tax: null if not printed."""


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def match_lines(truth: list[InvoiceLine], reading: list[InvoiceLine]) -> list[tuple[int, int]]:
    """Pair truth lines with reading lines, best description match first, each used once."""
    candidates = sorted(
        (
            (similarity(t.description, r.description), ti, ri)
            for ti, t in enumerate(truth)
            for ri, r in enumerate(reading)
        ),
        reverse=True,
    )
    used_truth: set[int] = set()
    used_reading: set[int] = set()
    pairs = []
    for score, ti, ri in candidates:
        if score < MATCH_THRESHOLD or ti in used_truth or ri in used_reading:
            continue
        pairs.append((ti, ri))
        used_truth.add(ti)
        used_reading.add(ri)
    return sorted(pairs)


def unit_matches(truth_unit: str, read_unit: str) -> bool:
    if not truth_unit:
        return True  # not printed, so not graded
    squash = lambda text: normalize(text).replace(" ", "")  # noqa: E731
    return squash(truth_unit) == squash(read_unit)


def line_errors(truth: InvoiceLine, reading: InvoiceLine) -> list[str]:
    errors = []
    for name in ("quantity", "unit_price", "line_total"):
        expected, got = getattr(truth, name), getattr(reading, name)
        if expected != got:
            errors.append(f"{truth.description}: {name} {got} (expected {expected})")
    if not unit_matches(truth.unit, reading.unit):
        errors.append(f"{truth.description}: unit {reading.unit!r} (expected {truth.unit!r})")
    return errors


def arithmetic_problems(reading: InvoiceExtraction) -> list[str]:
    """What code can check without knowing the truth: lines and totals must add up.

    This is the check the real feature would run before showing a reading to
    the manager; anything it finds is flagged for a human to correct.
    """
    problems = [
        f"{line.description}: {line.quantity} x {line.unit_price} != {line.line_total}"
        for line in reading.lines
        if abs(line.quantity * line.unit_price - line.line_total) > CENT
    ]
    line_sum = sum((line.line_total for line in reading.lines), Decimal("0"))
    if reading.subtotal is not None:
        if abs(line_sum - reading.subtotal) > CENT:
            problems.append(f"lines add up to {line_sum}, subtotal says {reading.subtotal}")
    elif abs(line_sum + (reading.tax or 0) - reading.total) > CENT:
        problems.append(f"lines add up to {line_sum}, amount due says {reading.total}")
    return problems


def same_number(a: str, b: str) -> bool:
    return normalize(a).replace(" ", "") == normalize(b).replace(" ", "")


@dataclass(frozen=True)
class Graded:
    invoice_id: str
    style: str
    reading_ok: bool
    number_correct: bool
    date_correct: bool
    total_correct: bool
    lines_expected: int
    lines_correct: int
    missed: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    line_errors: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    seconds: float = 0.0
    error: str | None = None
    reading: dict | None = None

    @property
    def perfect(self) -> bool:
        return (
            self.reading_ok
            and self.number_correct
            and self.date_correct
            and self.total_correct
            and self.lines_correct == self.lines_expected
            and not self.extra
        )

    @property
    def flagged(self) -> bool:
        """The arithmetic check (or a failed reading) would send this back for correction."""
        return not self.reading_ok or bool(self.problems)


def grade(invoice: Invoice, reading: InvoiceExtraction | None, seconds: float = 0.0, error: str | None = None) -> Graded:
    truth = invoice.truth()
    if reading is None:
        return Graded(
            invoice.id, invoice.style, False, False, False, False, len(truth.lines), 0,
            missed=[line.description for line in truth.lines], seconds=seconds, error=error,
        )
    pairs = match_lines(truth.lines, reading.lines)
    errors = [error for ti, ri in pairs for error in line_errors(truth.lines[ti], reading.lines[ri])]
    wrong = {ti for ti, ri in pairs if line_errors(truth.lines[ti], reading.lines[ri])}
    matched_truth = {ti for ti, _ in pairs}
    matched_reading = {ri for _, ri in pairs}
    return Graded(
        invoice_id=invoice.id,
        style=invoice.style,
        reading_ok=True,
        number_correct=same_number(truth.invoice_number, reading.invoice_number),
        date_correct=reading.invoice_date.strip() == truth.invoice_date,
        total_correct=reading.total == truth.total,
        lines_expected=len(truth.lines),
        lines_correct=len(matched_truth - wrong),
        missed=[line.description for i, line in enumerate(truth.lines) if i not in matched_truth],
        extra=[line.description for i, line in enumerate(reading.lines) if i not in matched_reading],
        line_errors=errors,
        problems=arithmetic_problems(reading),
        seconds=seconds,
        error=error,
        reading=reading.model_dump(mode="json"),
    )


def summarize(results: list[Graded]) -> dict:
    lines_expected = sum(r.lines_expected for r in results)
    lines_correct = sum(r.lines_correct for r in results)
    imperfect = [r for r in results if not r.perfect]
    line_accuracy = lines_correct / lines_expected if lines_expected else 0.0
    totals_correct = sum(r.total_correct for r in results)
    return {
        "readings": len(results),
        "perfect": sum(r.perfect for r in results),
        "no_reading": sum(not r.reading_ok for r in results),
        "numbers_correct": sum(r.number_correct for r in results),
        "dates_correct": sum(r.date_correct for r in results),
        "totals_correct": totals_correct,
        "lines_expected": lines_expected,
        "lines_correct": lines_correct,
        "line_accuracy": round(line_accuracy, 3),
        "lines_missed": sum(len(r.missed) for r in results),
        "lines_invented": sum(len(r.extra) for r in results),
        "imperfect_flagged_by_check": f"{sum(r.flagged for r in imperfect)}/{len(imperfect)}",
        "median_seconds": round(statistics.median(r.seconds for r in results), 2) if results else None,
        "go": line_accuracy >= GO_LINE_ACCURACY and totals_correct >= GO_TOTALS_SHARE * len(results),
    }


# --- running the model ------------------------------------------------------------


def build_model(timeout: float, think: bool) -> ChatOllama:
    return ChatOllama(
        base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
        model=os.environ.get("OLLAMA_MODEL", "qwen3.5:9b"),
        temperature=0,
        num_ctx=context_window(),
        reasoning=think,
        client_kwargs={"timeout": timeout},
    )


def image_message(path: Path) -> HumanMessage:
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return HumanMessage(
        content=[
            {"type": "text", "text": "Read this invoice."},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}},
        ]
    )


def read_invoice(model: ChatOllama, path: Path) -> tuple[InvoiceExtraction | None, float, str | None]:
    structured = model.with_structured_output(InvoiceExtraction, method="json_schema", include_raw=True)
    started = time.perf_counter()
    try:
        result = structured.invoke([SystemMessage(SYSTEM_PROMPT), image_message(path)])
    except Exception as exc:  # noqa: BLE001 - one failed call is a graded miss, not a crashed run
        return None, time.perf_counter() - started, type(exc).__name__
    seconds = time.perf_counter() - started
    if result.get("parsing_error") is not None or result.get("parsed") is None:
        return None, seconds, f"unparseable reading: {type(result.get('parsing_error')).__name__}"
    return result["parsed"], seconds, None


def selected(only: str | None) -> list[Invoice]:
    chosen = [i for i in INVOICES if only in (None, i.id, i.style)]
    if not chosen:
        raise SystemExit(f"No invoice matches --only {only!r}")
    return chosen


def print_result(result: Graded) -> None:
    mark = "PERFECT" if result.perfect else ("NO READING" if not result.reading_ok else "errors")
    print(
        f"{result.invoice_id} {result.style:<12} {mark:<10} lines {result.lines_correct}/{result.lines_expected} "
        f"total {'ok' if result.total_correct else 'WRONG'}  {result.seconds:.1f}s"
        + (f"  [{result.error}]" if result.error else "")
    )
    for detail in [*result.line_errors, *(f"missed: {m}" for m in result.missed), *(f"invented: {e}" for e in result.extra)]:
        print(f"    {detail}")
    if not result.perfect and result.reading_ok:
        print(f"    arithmetic check: {'; '.join(result.problems) or 'found nothing'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--only", help="One invoice id (inv03) or style (photo)")
    parser.add_argument("--think", choices=("on", "off"), default="off")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")

    model = build_model(args.timeout, args.think == "on")
    results = []
    for _ in range(args.repeats):
        for invoice in selected(args.only):
            path = IMAGES_DIR / f"{invoice.id}-{invoice.style}.png"
            reading, seconds, error = read_invoice(model, path)
            result = grade(invoice, reading, round(seconds, 2), error)
            print_result(result)
            results.append(result)

    summary = summarize(results)
    print(json.dumps(summary, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "eval": "invoice_reading",
            "run_date": date.today().isoformat(),
            "model": model.model,
            "think": args.think,
            "repeats": args.repeats,
            "only": args.only,
            "summary": summary,
            "results": [{**asdict(r), "perfect": r.perfect, "flagged": r.flagged} for r in results],
        }
        args.output.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
        print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
