"""Draw the sample invoices (invoice_cases.py) as PNG images with headless Chrome.

    python -m agents.evals.invoice_render            # writes agents/evals/invoices/*.png

The images are committed, so running the eval needs neither Chrome nor this
script. Re-run it only after changing invoice_cases.py. Every value on an image
comes from the case data, so the image and the graded answer always agree.
"""

import argparse
import html
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from .invoice_cases import INVOICES, RESTAURANT, Invoice

IMAGES_DIR = Path(__file__).parent / "invoices"
CHROME_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
)
CHROME_TIMEOUT_SECONDS = 60
SAMPLE_NOTICE = "Sample invoice made up for software testing."

BASE_CSS = """
* { box-sizing: border-box; margin: 0; }
body { font-family: Helvetica, Arial, sans-serif; color: #1d1d1f; background: #fff; }
.page { width: 820px; padding: 44px 48px; background: #fff; }
.head { display: flex; justify-content: space-between; align-items: flex-start; }
.supplier { font-size: 24px; font-weight: 700; }
.addr, .muted { color: #555; font-size: 13px; margin-top: 4px; }
.title { font-size: 28px; letter-spacing: 3px; font-weight: 700; text-align: right; }
.meta { font-size: 14px; text-align: right; margin-top: 6px; line-height: 1.5; }
.billto { margin: 26px 0 18px; font-size: 14px; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th { text-align: left; border-bottom: 2px solid #1d1d1f; padding: 8px 6px; }
td { border-bottom: 1px solid #ddd; padding: 8px 6px; vertical-align: top; }
.num { text-align: right; white-space: nowrap; }
.totals { margin-left: auto; margin-top: 16px; width: 300px; font-size: 14px; }
.totals div { display: flex; justify-content: space-between; padding: 4px 6px; }
.totals .due { font-weight: 700; font-size: 17px; border-top: 2px solid #1d1d1f; margin-top: 4px; padding-top: 8px; }
.note { margin-top: 20px; font-size: 13px; }
.foot { margin-top: 28px; font-size: 11px; color: #888; }
"""


def esc(value: object) -> str:
    return html.escape(str(value))


def usd(value: Decimal, sign: bool = True) -> str:
    text = f"{value:,.2f}"
    return f"${text}" if sign else text


def qty(value: Decimal) -> str:
    return f"{value.normalize():f}"


def header(invoice: Invoice, date_text: str, title: str = "INVOICE") -> str:
    return f"""
<div class="head">
  <div><div class="supplier">{esc(invoice.supplier)}</div><div class="addr">{esc(invoice.supplier_address)}</div></div>
  <div><div class="title">{title}</div>
    <div class="meta">Invoice no. <b>{esc(invoice.invoice_number)}</b><br>Date: {esc(date_text)}</div></div>
</div>
<div class="billto"><b>Bill to:</b> {esc(RESTAURANT)}</div>"""


def totals(invoice: Invoice, sign: bool = True, discount_label: str = "Discount") -> str:
    rows = [("Subtotal", usd(invoice.subtotal, sign))]
    if invoice.discount:
        rows.append((discount_label, "-" + usd(invoice.discount, sign)))
    if invoice.delivery:
        rows.append(("Delivery charge", usd(invoice.delivery, sign)))
    if invoice.tax_rate:
        rows.append((f"Sales tax {invoice.tax_rate * 100:.2f}% (taxable items)", usd(invoice.tax, sign)))
    body = "".join(f"<div><span>{esc(a)}</span><span>{esc(b)}</span></div>" for a, b in rows)
    return f'<div class="totals">{body}<div class="due"><span>Amount due</span><span>{usd(invoice.total, sign)}</span></div></div>'


def footer() -> str:
    return f'<div class="foot">{SAMPLE_NOTICE}</div>'


def standard_table(invoice: Invoice, sign: bool = True) -> str:
    rows = "".join(
        f"<tr><td>{esc(line.description)}</td><td class='num'>{qty(line.quantity)}</td><td>{esc(line.unit)}</td>"
        f"<td class='num'>{usd(line.unit_price, sign)}</td><td class='num'>{usd(line.line_total, sign)}</td></tr>"
        for line in invoice.lines
    )
    return (
        "<table><tr><th>Description</th><th class='num'>Qty</th><th>Unit</th>"
        f"<th class='num'>Unit price</th><th class='num'>Amount</th></tr>{rows}</table>"
    )


def standard_page(invoice: Invoice, date_text: str, sign: bool = True, extra_css: str = "", **kw: str) -> str:
    body = header(invoice, date_text) + standard_table(invoice, sign) + totals(invoice, sign, **kw) + footer()
    return page(body, extra_css)


def page(body: str, extra_css: str = "", wrapper: str = "") -> str:
    inner = f'<div class="page">{body}</div>'
    content = wrapper.replace("{page}", inner) if wrapper else inner
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{BASE_CSS}{extra_css}</style></head><body>{content}</body></html>"


def render_clean(invoice: Invoice) -> str:
    return standard_page(invoice, invoice.invoice_date.strftime("%b %-d, %Y"))


def render_packs(invoice: Invoice) -> str:
    return standard_page(invoice, invoice.invoice_date.strftime("%m/%d/%Y"))


def render_short_ship(invoice: Invoice) -> str:
    rows = "".join(
        f"<tr><td>{esc(line.description)}</td><td class='num'>{qty(line.ordered or line.quantity)}</td>"
        f"<td class='num'><b>{qty(line.quantity)}</b></td><td>{esc(line.unit)}</td>"
        f"<td class='num'>{usd(line.unit_price)}</td><td class='num'>{usd(line.line_total)}</td></tr>"
        for line in invoice.lines
    )
    table = (
        "<table><tr><th>Description</th><th class='num'>Ordered</th><th class='num'>Shipped</th><th>Unit</th>"
        f"<th class='num'>Price</th><th class='num'>Amount</th></tr>{rows}</table>"
    )
    note = f'<div class="note"><b>Note:</b> {esc(invoice.note)}</div>'
    body = header(invoice, invoice.invoice_date.isoformat()) + table + totals(invoice) + note + footer()
    return page(body)


def render_photo(invoice: Invoice) -> str:
    css = """
body { background: #5b4a3c; padding: 60px 70px; }
.desk { transform: rotate(-2.2deg); box-shadow: 0 18px 40px rgba(0,0,0,.55); width: 820px; position: relative; }
.desk::after { content: ""; position: absolute; inset: 0;
  background: linear-gradient(115deg, rgba(255,255,255,.0) 40%, rgba(255,240,200,.18) 60%, rgba(0,0,0,.22) 100%); }
.page { background: #f6f3ec; }
"""
    body = header(invoice, invoice.invoice_date.strftime("%d %b %Y")) + standard_table(invoice) + totals(invoice) + footer()
    return page(body, css, wrapper='<div class="desk">{page}</div>')


def render_faded(invoice: Invoice) -> str:
    css = """
.page { color: #8a8a8a; filter: blur(0.7px) contrast(0.8); background: #fbfaf6; }
th { border-bottom-color: #aaa; } .totals .due { border-top-color: #aaa; }
"""
    return standard_page(invoice, invoice.invoice_date.strftime("%m/%d/%y"), sign=False, extra_css=css)


def render_handwritten(invoice: Invoice) -> str:
    css = """
.page { font-family: "Bradley Hand", "Noteworthy", "Segoe Print", cursive; font-size: 22px; color: #1f2f6b;
  background: repeating-linear-gradient(#fffef6 0 35px, #b9d3ee 35px 36px); line-height: 36px; width: 700px; }
.hw-title { font-size: 30px; } .hw-line { padding-left: 12px; } .hw-total { margin-top: 10px; font-size: 26px; }
"""
    lines = "".join(
        f'<div class="hw-line">{qty(line.quantity)} {esc(line.unit)} {esc(line.description)} '
        f"@ {line.unit_price:.2f} = {line.line_total:.2f}</div>"
        for line in invoice.lines
    )
    body = (
        f'<div class="hw-title">{esc(invoice.supplier)} - delivery note / invoice</div>'
        f"<div>No. {esc(invoice.invoice_number)} &nbsp; {invoice.invoice_date.strftime('%b %-d %Y')}</div>"
        f"<div>For: {esc(RESTAURANT)}</div>{lines}"
        f'<div class="hw-total">Total due ${invoice.total:.2f}</div>'
        f'<div class="foot" style="font-family:Helvetica">{SAMPLE_NOTICE}</div>'
    )
    return page(body, css)


def render_codes(invoice: Invoice) -> str:
    rows = "".join(
        f"<tr><td>{esc(line.code)}</td><td style='width:300px'>{esc(line.description)}</td>"
        f"<td class='num'>{qty(line.quantity)}</td><td>{esc(line.unit.upper())}</td>"
        f"<td class='num'>{usd(line.unit_price)}</td><td>{'T' if line.taxable else ''}</td>"
        f"<td class='num'>{usd(line.line_total)}</td></tr>"
        for line in invoice.lines
    )
    table = (
        "<table><tr><th>Item</th><th>Description</th><th class='num'>Qty</th><th>UOM</th>"
        f"<th class='num'>Price</th><th>Tax</th><th class='num'>Ext.</th></tr>{rows}</table>"
    )
    body = header(invoice, invoice.invoice_date.strftime("%m-%d-%Y")) + table + totals(invoice) + footer()
    return page(body)


def render_long(invoice: Invoice) -> str:
    css = "table, .totals, .meta { font-size: 12px; } td, th { padding: 5px 6px; }"
    return standard_page(invoice, invoice.invoice_date.strftime("%B %-d, %Y"), extra_css=css)


def render_discount(invoice: Invoice) -> str:
    return standard_page(invoice, invoice.invoice_date.strftime("%m/%d/%Y"), discount_label="Loyalty discount")


def render_receipt(invoice: Invoice) -> str:
    css = """
.page { width: 380px; font-family: Menlo, Courier, monospace; font-size: 14px; padding: 28px 24px; background: #fdfdf9; }
.c { text-align: center; } .r { display: flex; justify-content: space-between; } .dash { border-top: 1px dashed #333; margin: 10px 0; }
"""
    items = "".join(
        f"<div>{esc(line.description.upper())}</div>"
        f'<div class="r"><span>&nbsp;&nbsp;{qty(line.quantity)} x {line.unit_price:.2f}</span><span>{line.line_total:.2f}</span></div>'
        for line in invoice.lines
    )
    body = (
        f'<div class="c"><b>{esc(invoice.supplier.upper())}</b><br>{esc(invoice.supplier_address)}</div>'
        f'<div class="dash"></div><div>RECEIPT {esc(invoice.invoice_number)}</div>'
        f"<div>{invoice.invoice_date.strftime('%m/%d/%Y')} 14:32</div><div class='dash'></div>{items}"
        f'<div class="dash"></div><div class="r"><span>SUBTOTAL</span><span>{invoice.subtotal:.2f}</span></div>'
        f'<div class="r"><span>TAX</span><span>{invoice.tax:.2f}</span></div>'
        f'<div class="r"><b>TOTAL</b><b>{invoice.total:.2f}</b></div>'
        f'<div class="foot c">{SAMPLE_NOTICE}</div>'
    )
    return page(body, css)


RENDERERS: dict[str, Callable[[Invoice], str]] = {
    "clean": render_clean,
    "packs": render_packs,
    "short_ship": render_short_ship,
    "photo": render_photo,
    "faded": render_faded,
    "handwritten": render_handwritten,
    "codes": render_codes,
    "long": render_long,
    "discount": render_discount,
    "receipt": render_receipt,
}


def window_size(invoice: Invoice) -> tuple[int, int]:
    if invoice.style == "receipt":
        return 380, 280 + 44 * len(invoice.lines)
    width = 960 if invoice.style == "photo" else 820
    return width, 470 + 46 * len(invoice.lines) + (120 if invoice.style == "photo" else 0)


def find_chrome() -> str:
    for candidate in CHROME_PATHS:
        found = shutil.which(candidate) or (candidate if Path(candidate).exists() else None)
        if found:
            return found
    raise SystemExit("Chrome not found; install Google Chrome to render the invoices.")


def screenshot(chrome: str, html_text: str, out: Path, size: tuple[int, int]) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "invoice.html"
        source.write_text(html_text, encoding="utf-8")
        subprocess.run(
            [
                chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                f"--user-data-dir={tmp}/profile", f"--window-size={size[0]},{size[1]}",
                f"--screenshot={out}", source.as_uri(),
            ],
            check=True, capture_output=True, timeout=CHROME_TIMEOUT_SECONDS,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=IMAGES_DIR)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    chrome = find_chrome()
    for invoice in INVOICES:
        target = args.out / f"{invoice.id}-{invoice.style}.png"
        screenshot(chrome, RENDERERS[invoice.style](invoice), target, window_size(invoice))
        print(f"wrote {target}")


if __name__ == "__main__":
    main()
