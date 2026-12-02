"""Sample supplier invoices for the invoice-reading test, and their true values.

These are the single source of truth: invoice_render.py draws the images from
them, and invoice_eval.py grades a model's reading against them, so an image and
its answer can't drift apart. Every invoice is made up (fictional suppliers,
labelled as a sample); the items are the Takeaway R2 demo restaurant's
ingredients, so a later step can test matching lines to stock.

Each invoice tests one thing a real photo makes hard (STYLE notes below).
Totals are computed here with Decimal, never typed by hand.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from ..schemas.invoice import InvoiceExtraction, InvoiceLine

CENT = Decimal("0.01")
ZERO = Decimal("0")
RESTAURANT = "Takeaway R2 (demo)"

STYLES = {
    "clean": "Plain printed table, no tax",
    "packs": "Pack units (bag 10 kg, case 6 x 1 kg) and a delivery charge in the totals",
    "short_ship": "Ordered vs shipped columns; two items short-shipped",
    "photo": "Phone photo: page tilted on a desk, uneven light",
    "faded": "Faded, slightly blurred print",
    "handwritten": "Handwritten delivery note on lined paper",
    "codes": "Item codes, long wrapped descriptions, tax on one non-food line",
    "long": "Fourteen lines in a small font",
    "discount": "Loyalty discount in the totals",
    "receipt": "Narrow cash-and-carry receipt, quantity x price on a second line",
}


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Line:
    description: str
    quantity: Decimal
    # As printed; "" when the invoice prints no unit (the receipt), so it isn't graded.
    unit: str
    unit_price: Decimal
    # The R2 ingredient this line restocks; None for items that aren't ingredients.
    ingredient: str | None
    ordered: Decimal | None = None
    code: str | None = None
    taxable: bool = False

    @property
    def line_total(self) -> Decimal:
        return money(self.quantity * self.unit_price)


@dataclass(frozen=True)
class Invoice:
    id: str
    style: str
    supplier: str
    supplier_address: str
    invoice_number: str
    invoice_date: date
    lines: tuple[Line, ...]
    tax_rate: Decimal = ZERO
    delivery: Decimal = ZERO
    discount: Decimal = ZERO
    note: str = ""

    @property
    def subtotal(self) -> Decimal:
        return sum((line.line_total for line in self.lines), ZERO)

    @property
    def tax(self) -> Decimal:
        taxable = sum((line.line_total for line in self.lines if line.taxable), ZERO)
        return money(taxable * self.tax_rate)

    @property
    def total(self) -> Decimal:
        return self.subtotal - self.discount + self.delivery + self.tax

    def truth(self) -> InvoiceExtraction:
        return InvoiceExtraction(
            supplier=self.supplier,
            invoice_number=self.invoice_number,
            invoice_date=self.invoice_date.isoformat(),
            lines=[
                InvoiceLine(
                    description=line.description,
                    quantity=line.quantity,
                    unit=line.unit,
                    unit_price=line.unit_price,
                    line_total=line.line_total,
                )
                for line in self.lines
            ],
            subtotal=self.subtotal,
            tax=self.tax,
            total=self.total,
        )


def L(description: str, quantity: str, unit: str, price: str, ingredient: str | None, **extra) -> Line:  # noqa: N802
    return Line(description, Decimal(quantity), unit, Decimal(price), ingredient, **extra)


INVOICES: tuple[Invoice, ...] = (
    Invoice(
        "inv01", "clean", "Eastbay Fresh Produce", "2150 Harbor Way, Oakland, CA",
        "EFP-10482", date(2026, 11, 23),
        (
            L("Yellow onions", "10", "kg", "1.10", "Onion"),
            L("Russet potatoes", "15", "kg", "0.95", "Potato"),
            L("Garlic, peeled", "2", "kg", "4.80", "Garlic"),
            L("Fresh ginger root", "1.5", "kg", "5.20", "Ginger"),
            L("Fresh mint", "0.5", "kg", "9.00", "Fresh mint"),
        ),
    ),
    Invoice(
        "inv02", "packs", "Delta Dry Goods Co.", "88 Industrial Pkwy, Hayward, CA",
        "DDG-26-0917", date(2026, 11, 24),
        (
            L("Basmati Rice Extra Long Grain", "3", "bag 10 kg", "18.50", "Basmati rice (dry)"),
            L("Atta Wholemeal Chapati Flour", "2", "bag 10 kg", "14.75", "Wholemeal chapati flour (atta)"),
            L("Gram Flour (Besan)", "4", "bag 2 kg", "6.40", "Gram flour (besan)"),
            L("Sultanas Seedless", "2", "case (6 x 1 kg)", "41.70", "Sultanas"),
            L("Desiccated Coconut Fine", "1", "bag 5 kg", "22.90", "Desiccated coconut"),
            L("Vegetable Oil", "2", "jug 20 L", "38.60", "Vegetable oil"),
        ),
        delivery=Decimal("12.00"),
    ),
    Invoice(
        "inv03", "short_ship", "Mission Dairy Supply", "410 Alameda St, San Leandro, CA",
        "MDS-55120", date(2026, 11, 25),
        (
            L("Unsalted butter, 1 lb block", "24", "lb", "4.15", "Butter", ordered=Decimal("24")),
            L("Heavy (double) cream, 1 qt", "8", "qt", "5.60", "Double cream", ordered=Decimal("12")),
            L("Plain whole-milk yogurt, 32 oz", "10", "tub", "3.85", "Plain yoghurt", ordered=Decimal("10")),
            L("Ghee, 32 oz jar", "4", "jar", "11.20", "Ghee", ordered=Decimal("6")),
        ),
        note="Backordered: 4 qt heavy cream, 2 jars ghee. Not billed on this invoice.",
    ),
    Invoice(
        "inv04", "photo", "Harbor Meats Wholesale", "17 Pier Rd, Richmond, CA",
        "HMW-77341", date(2026, 11, 26),
        (
            L("Chicken breast, boneless skinless", "18.5", "lb", "3.40", "Chicken breast (raw)"),
            L("Lamb mince 80/20", "12", "lb", "6.25", "Lamb mince (raw)"),
            L("Chicken bones for stock", "10", "lb", "0.80", None),
        ),
    ),
    Invoice(
        "inv05", "faded", "Golden Gate Spice Traders", "5 Clement Ave, Alameda, CA",
        "GGS-3308", date(2026, 11, 20),
        (
            L("Garam masala blend", "2", "kg", "16.80", "Curry spice mix (ground spices)"),
            L("Turmeric, ground", "1", "kg", "9.40", "Curry spice mix (ground spices)"),
            L("Kashmiri chilli powder", "1", "kg", "12.60", "Curry spice mix (ground spices)"),
            L("Ground almonds", "2", "kg", "15.25", "Ground almonds"),
            L("Mango chutney, 2.2 lb jar", "6", "jar", "7.35", "Mango chutney (jarred)"),
            L("Papadums, plain, 400 g", "10", "pack", "3.10", "Papadum (uncooked)"),
        ),
    ),
    Invoice(
        "inv06", "handwritten", "Sunny Acres Farm", "Rt 4, Brentwood, CA",
        "SAF-118", date(2026, 11, 27),
        (
            L("Spinach", "4", "kg", "3.50", "Spinach"),
            L("Button mushrooms", "3", "kg", "5.80", "Mushrooms"),
            L("Mint", "12", "bunch", "0.75", "Fresh mint"),
        ),
    ),
    Invoice(
        "inv07", "codes", "Pacific Restaurant Supply", "1200 Marina Blvd, San Leandro, CA",
        "PRS-INV-204417", date(2026, 11, 23),
        (
            L("Chopped tomatoes in juice, #10 can, 6 cans per case, product of Italy", "3", "case", "24.90",
              "Chopped tomatoes (tinned)", code="RS-1102"),
            L("Granulated cane sugar, extra fine, 25 lb bag", "1", "bag", "17.45", "Sugar", code="RS-2210"),
            L("All-purpose plain flour, unbleached, 50 lb bag", "1", "bag", "21.30", "Plain flour", code="RS-3015"),
            L("Takeout container 16 oz, black base, 150 per case", "2", "case", "32.50", None,
              code="RS-9001", taxable=True),
        ),
        tax_rate=Decimal("0.0875"),
    ),
    Invoice(
        "inv08", "long", "Bay Area Food Distributors", "3300 Wiegman Rd, Hayward, CA",
        "BAFD-889210", date(2026, 11, 28),
        (
            L("Basmati rice, 20 kg bag", "2", "bag", "34.80", "Basmati rice (dry)"),
            L("Onions, yellow, 50 lb sack", "2", "sack", "22.50", "Onion"),
            L("Potatoes, russet, 50 lb sack", "1", "sack", "19.75", "Potato"),
            L("Chicken breast, fresh", "40", "lb", "3.35", "Chicken breast (raw)"),
            L("Lamb mince", "20", "lb", "6.10", "Lamb mince (raw)"),
            L("Butter, unsalted", "10", "lb", "4.05", "Butter"),
            L("Heavy cream, 1 qt", "6", "qt", "5.45", "Double cream"),
            L("Plain yogurt, 32 oz", "8", "tub", "3.80", "Plain yoghurt"),
            L("Chopped tomatoes, #10 can", "6", "can", "4.20", "Chopped tomatoes (tinned)"),
            L("Vegetable oil, 35 lb jug", "1", "jug", "41.90", "Vegetable oil"),
            L("Garlic, peeled, 5 lb jar", "2", "jar", "13.60", "Garlic"),
            L("Ginger root, fresh", "5", "lb", "2.70", "Ginger"),
            L("Baby spinach, 4 lb case", "2", "case", "11.25", "Spinach"),
            L("Sugar, granulated, 10 lb", "1", "bag", "7.95", "Sugar"),
        ),
        delivery=Decimal("15.00"),
    ),
    Invoice(
        "inv09", "discount", "Valley Wholesale Club", "640 Oak Grove Rd, Concord, CA",
        "VWC-4471-26", date(2026, 11, 29),
        (
            L("Ghee, 1.6 kg tin", "3", "tin", "19.95", "Ghee"),
            L("Double cream, 1 L carton", "6", "carton", "4.60", "Double cream"),
            L("Ground almonds, 1 kg", "1", "bag", "14.50", "Ground almonds"),
            L("Mushrooms, 2 kg box", "2", "box", "9.80", "Mushrooms"),
        ),
        discount=Decimal("10.00"),
    ),
    Invoice(
        "inv10", "receipt", "Lotus Cash & Carry", "220 University Ave, Berkeley, CA",
        "R-0045871", date(2026, 11, 30),
        (
            L("Papadum plain 200g", "5", "", "2.49", "Papadum (uncooked)"),
            L("Mango chutney 340g", "4", "", "3.29", "Mango chutney (jarred)"),
            L("Curry powder 400g", "2", "", "4.99", "Curry spice mix (ground spices)"),
            L("Mint fresh bunch", "6", "", "0.99", "Fresh mint"),
            L("Coconut desiccated 500g", "2", "", "3.49", "Desiccated coconut"),
        ),
    ),
)

INVOICES_BY_ID = {invoice.id: invoice for invoice in INVOICES}
