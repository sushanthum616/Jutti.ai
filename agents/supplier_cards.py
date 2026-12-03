"""Product cards for supplier answers: photo, product, price and link, built in code.

The supplier-check skill answers in text, one supplier per line with a link and a
price. This module turns those lines into cards the Assistant can draw, and it
trusts nothing the model wrote except which links it chose:

- A card is made only for a link that this question's web_search or fetch_page
  actually returned. A link the model made up gets no card.
- A price is shown only if that same amount appears in the text the tools
  returned for that link (the page read, or the search snippet). The card shows
  the source's own wording, such as "$27.11/Bag". A price the model got wrong
  or invented is dropped, and the card says the price is not listed.
- The photo comes from the page or the search provider, never from the model.
  It is picked by code: the image that sits next to that price on the page, an
  image whose alt text names the product, the page's preview image, or a search
  image hosted by the same store. If none fits, the card has no photo.

The page image lists travel as the tool messages' artifacts, which the model
never sees, so they cost no context and can't be used to steer it.
"""

import json
import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlsplit

from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage

from .schemas.assistant import ProductCard
from .tools.web_safety import (
    PAGE_TOOL,
    URL_IN_TEXT,
    SEARCH_TOOL,
    links_in_text,
    normalize_url,
    public_url_problem,
)

MAX_CARDS = 3
# Page image candidates kept per page, in page order.
MAX_PAGE_IMAGES = 40
# An image counts as "next to" a price when the price comes within this many
# characters after it (listing pages put each product's photo just before its text).
NEAR_PRICE_CHARS = 700
MAX_TITLE_CHARS = 120
MAX_IMAGE_URL_CHARS = 1000
# "$27.11", "$1,234", "$ 5.50"; an optional unit right after it: "/Bag", "/ lb".
PRICE = re.compile(r"\$\s?(\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?)(\s?/\s?[A-Za-z]{1,12})?")
MARKDOWN_IMAGE = re.compile(r"!\[([^\]]*)\]\(\s*([^)\s]+)")
HEADING = re.compile(r"^#{1,3}\s+(.+)$", re.MULTILINE)
WORD = re.compile(r"[a-z0-9]+")
# Images that are never product photos.
NOT_A_PHOTO = re.compile(r"\.svg(\?|$)|logo|icon|sprite|placeholder|badge|banner|seo_category|topper|unsplash",
                         re.IGNORECASE)
PREVIEW_IMAGE = re.compile(r"opengraph|og[-_]?image|og:image", re.IGNORECASE)
WEB_SOURCES_PREFIX = "Web sources"
SUBSCRIPTION_UNIT = re.compile(r"/(month|mo|year|yr|week|wk)", re.IGNORECASE)
MARKDOWN_MARKS = re.compile(r"[*_`]+|^#+")
# "1. ", "2) ", "- ", "* ", "• " at the start of a line.
BULLET = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*•])\s+")
PRICE_LABEL = re.compile(r"(?:plus member |bulk |wholesale |unit )?(?:price|cost)(?: per \w+)?", re.IGNORECASE)


# --- collected while the tools run (stored as tool artifacts) ---------------


def _photo_url(raw: str, base: str) -> str | None:
    url = urljoin(base, raw.strip())
    if len(url) > MAX_IMAGE_URL_CHARS or not url.lower().startswith("https://"):
        return None
    if public_url_problem(url) or NOT_A_PHOTO.search(url):
        return None
    return url


def _amount(text: str) -> Decimal | None:
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def page_images(raw_content: str, page_url: str, provider_images: Iterable[object] = ()) -> list[dict]:
    """Image candidates for one page read: each with its alt text and the first
    price that follows it closely. The provider's first image (often the page's
    preview image) is kept as a fallback."""
    candidates: list[dict] = []
    for match in MARKDOWN_IMAGE.finditer(raw_content):
        url = _photo_url(match.group(2), page_url)
        if url is None:
            continue
        after = raw_content[match.end(): match.end() + NEAR_PRICE_CHARS]
        price = PRICE.search(after)
        candidates.append({
            "url": url,
            "alt": " ".join(match.group(1).split())[:MAX_TITLE_CHARS],
            "near_price": str(_amount(price.group(1))) if price else None,
        })
        if len(candidates) >= MAX_PAGE_IMAGES:
            break
    preview = next((u for u in (_photo_url(i, page_url) for i in provider_images if isinstance(i, str)) if u), None)
    if preview:
        candidates.append({"url": preview, "alt": "", "near_price": None, "preview": True})
    return candidates


def search_images(provider_images: Iterable[object]) -> list[dict]:
    """The search provider's images for the query ({url, title}); not tied to a result yet."""
    images = []
    for item in provider_images:
        url = item.get("url") if isinstance(item, dict) else item if isinstance(item, str) else None
        if not isinstance(url, str):
            continue
        photo = _photo_url(url, url)
        if photo:
            title = item.get("title") if isinstance(item, dict) else None
            images.append({"url": photo, "title": " ".join(str(title or "").split())[:MAX_TITLE_CHARS]})
    return images


# --- built after the run ----------------------------------------------------


def _this_question(messages: list[BaseMessage]) -> list[BaseMessage]:
    for index in range(len(messages) - 1, -1, -1):
        if isinstance(messages[index], HumanMessage):
            return messages[index:]
    return []


def _result(message: ToolMessage) -> dict | None:
    try:
        result = json.loads(message.content)
    except (TypeError, ValueError):
        return None
    return result if isinstance(result, dict) and "error" not in result else None


class _Source:
    """What the tools returned for one link."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.title = ""
        self.texts: list[str] = []
        self.images: list[dict] = []
        self.read = False  # fetch_page read it (not only a search result)


def _sources(messages: list[BaseMessage]) -> tuple[dict[str, _Source], list[dict]]:
    """Links returned this question (normalized -> source) and the search images."""
    sources: dict[str, _Source] = {}
    found_images: list[dict] = []
    for message in _this_question(messages):
        if not isinstance(message, ToolMessage) or (result := _result(message)) is None:
            continue
        artifact = message.artifact if isinstance(message.artifact, dict) else {}
        if message.name == SEARCH_TOOL:
            for item in result.get("results", []):
                if isinstance(item, dict) and isinstance(item.get("url"), str):
                    source = sources.setdefault(normalize_url(item["url"]), _Source(item["url"]))
                    source.title = source.title or str(item.get("title") or "")
                    source.texts.append(str(item.get("snippet") or ""))
            found_images += [i for i in artifact.get("images", []) if isinstance(i, dict)]
        elif message.name == PAGE_TOOL and isinstance(result.get("url"), str):
            source = sources.setdefault(normalize_url(result["url"]), _Source(result["url"]))
            source.read = True
            text = str(result.get("text") or "")
            source.texts.append(text)
            if not source.title and (heading := HEADING.search(text)):
                source.title = heading.group(1).strip()
            source.images += [i for i in artifact.get("images", []) if isinstance(i, dict)]
    return sources, found_images


def _shown_price(amount: Decimal, source: _Source) -> str | None:
    """The source's own wording of `amount` ("$27.11/Bag"), or None if it doesn't show it.
    A price per month or year is a subscription fee, not a product's price."""
    for text in source.texts:
        for shown in PRICE.finditer(text):
            unit = (shown.group(2) or "").replace(" ", "")
            if _amount(shown.group(1)) == amount and not SUBSCRIPTION_UNIT.fullmatch(unit):
                return f"${shown.group(1)}{unit}"
    return None


def _verified_price(line: str, source: _Source) -> tuple[str | None, Decimal | None]:
    """The source's own wording of the first price in `line` that the source shows."""
    found = _first_verified(line, [source])
    return (found[1], found[2]) if found else (None, None)


def _first_verified(text: str, sources: list[_Source]) -> tuple[_Source, str, Decimal] | None:
    """The first price stated in `text` (in order) that one of `sources` shows, with that source.
    The order matters: "$27.11/Bag ($0.08/Ounce)" means $27.11, even if another page shows $0.08."""
    for claimed in PRICE.finditer(text):
        amount = _amount(claimed.group(1))
        if amount is None:
            continue
        for source in sources:
            if (shown := _shown_price(amount, source)) is not None:
                return source, shown, amount
    return None


def _words(text: str) -> set[str]:
    return set(WORD.findall(text.lower()))


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def _store_key(url: str) -> str:
    """"webstaurantstore" for https://www.webstaurantstore.com/..."""
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    parts = host.split(".")
    return parts[-2] if len(parts) >= 2 else host


def _photo(source: _Source, amount: Decimal | None, title: str, found_images: list[dict]) -> str | None:
    if amount is not None:
        for image in source.images:
            if image.get("near_price") and _amount(str(image["near_price"])) == amount:
                return image["url"]
    wanted = _words(title)
    if wanted:
        for image in source.images:
            alt = _words(str(image.get("alt") or ""))
            if alt and len(alt & wanted) >= max(2, len(wanted) // 2):
                return image["url"]
    preview = next((i["url"] for i in source.images if i.get("preview")), None)
    if preview and PREVIEW_IMAGE.search(preview):
        return preview
    key = _store_key(source.url)
    if len(key) >= 3:
        for image in found_images:
            if key in (urlsplit(image["url"]).hostname or ""):
                return image["url"]
    return preview


def _answer_lines(answer: str) -> list[str]:
    return [line for line in answer.splitlines() if not line.strip().startswith(WEB_SOURCES_PREFIX)]


def _supplier_blocks(answer: str, sources: dict[str, _Source]) -> list[tuple[_Source, str]]:
    """Each supplier the answer names, with its text: from the line holding its link
    down to the next supplier's link. Models often put the price on the next line
    ("- 50 lb bulk bag: $134.40"), so a single line is not enough."""
    blocks: list[tuple[_Source, list[str]]] = []
    used: set[str] = set()
    for line in _answer_lines(answer):
        known = [normalize_url(link) for link in links_in_text(line) if normalize_url(link) in sources]
        fresh = next((key for key in known if key not in used), None)
        if fresh is not None:
            used.add(fresh)
            blocks.append((sources[fresh], [line]))
        elif blocks:
            blocks[-1][1].append(line)
    return [(source, "\n".join(lines)) for source, lines in blocks]


def _table_row(line: str) -> list[str] | None:
    """A markdown table body row's cells, or None for other lines, the header row
    ("Product | Size | Price", no price in it) and the |---| separator."""
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    if not line.strip().startswith("|") or len(cells) < 2 or all(set(c) <= set("-: ") for c in cells):
        return None
    return cells if any(PRICE.search(cell) for cell in cells) else None


def _clean(text: str) -> str:
    text = URL_IN_TEXT.sub("", BULLET.sub("", text)).replace("()", "")
    return " ".join(MARKDOWN_MARKS.sub("", text).split()).strip(" -:–")


def _is_weak_name(name: str) -> bool:
    """A name that is only a size or a label ("20 lb bag", "Price", "Plus Member Price")."""
    return not name or name[0].isdigit() or bool(PRICE_LABEL.fullmatch(name))


def _product_lines(answer: str) -> list[tuple[str, str]]:
    """(product name, its text) for each line of the answer that states a price, in order.
    The 9B writes products as numbered items, bullets under a bold heading, or table rows,
    so any line with a price counts. Its name is the text before the price, joined to the
    nearest heading above when that text is only a size or a label."""
    products: list[tuple[str, str]] = []
    heading = ""
    for line in _answer_lines(answer):
        stripped = line.strip()
        if not stripped:
            continue
        cells = _table_row(stripped)
        if cells is not None:
            products.append((_clean(cells[0]), " ".join(cells)))
            continue
        if stripped.startswith("|"):
            continue  # table header or separator
        price = PRICE.search(stripped)
        if price is None:
            heading = _clean(stripped)
            continue
        name = _clean(stripped[: price.start()])
        if _is_weak_name(name) and heading:
            name = heading if PRICE_LABEL.fullmatch(name or "price") else f"{heading}, {name}"
        products.append((name, stripped))
    return products


def _product_cards(answer: str, sources: dict[str, _Source], found_images: list[dict]) -> list[ProductCard]:
    """Several products from one store ("What does rice cost at X?"): the answer lists
    products with no link of their own. A product becomes a card only if its price appears
    in what the tools returned for a link (pages read first, then search snippets, the same
    check as for supplier links); the photo is the one next to that price."""
    pages = sorted(sources.values(), key=lambda source: not source.read)
    cards: list[ProductCard] = []
    for name, text in _product_lines(answer):
        if any(normalize_url(link) not in sources for link in links_in_text(text)):
            continue  # it points somewhere the tools never returned
        found = _first_verified(text, pages)
        if found is None:
            continue
        source, price, amount = found
        if any(card.price == price and card.url == source.url for card in cards):
            continue  # the same product stated twice
        title = (name or source.title or _store_key(source.url))[:MAX_TITLE_CHARS]
        cards.append(ProductCard(
            supplier=(urlsplit(source.url).hostname or "").removeprefix("www."),
            title=title,
            url=source.url,
            price=price,
            image_url=_photo(source, amount, title, found_images),
        ))
        if len(cards) >= MAX_CARDS:
            break
    return cards


def build_product_cards(answer: str, messages: list[BaseMessage]) -> list[ProductCard]:
    """Cards for the suppliers the answer names, in the answer's order, at most MAX_CARDS.
    When it names no supplier links (one store, several products), cards for its
    numbered products whose prices a page read shows."""
    sources, found_images = _sources(messages)
    if not sources:
        return []
    blocks = _supplier_blocks(answer, sources)
    if not blocks:
        return _product_cards(answer, sources, found_images)
    cards: list[ProductCard] = []
    for source, text in blocks[:MAX_CARDS]:
        # Its own page first; then other pages of the same store read this question (a
        # product page often omits the price that the store's listing page shows).
        same_store = [s for s in sources.values() if s is not source and _host(s.url) == _host(source.url)]
        found = _first_verified(text, [source, *same_store])
        price, amount = (found[1], found[2]) if found else (None, None)
        title = " ".join((source.title or _store_key(source.url)).split())[:MAX_TITLE_CHARS]
        cards.append(ProductCard(
            supplier=(urlsplit(source.url).hostname or "").removeprefix("www."),
            title=title,
            url=source.url,
            price=price,
            image_url=_photo(source, amount, title, found_images),
        ))
    return cards
