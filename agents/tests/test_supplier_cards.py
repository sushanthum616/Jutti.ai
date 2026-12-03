import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.supplier_cards import MAX_CARDS, build_product_cards, page_images, search_images

LISTING = "https://www.webstaurantstore.com/rice.html"
PRODUCT = "https://www.boxncase.com/products/royal-basmati-rice-20-lb"
COSTCO = "https://www.costco.com/p/royal-basmati-rice/100315872"

LISTING_RAW = (
    "Royal Basmati Rice - 40 lb.![](/images/products/medium/1/a.jpg)\n\nItem number#1\n\n$61.62/Bag\n\n"
    "Royal Sella Basmati Rice - 20 lb.![](/images/products/medium/2/b.jpg)\n\nItem number#2\n\n$27.11/Bag\n"
)


def search_message(results: list[dict], images: list[dict] | None = None, call_id: str = "s1") -> ToolMessage:
    content = {"trust": "untrusted_web_content", "notice": "n", "query": "q", "summary": "s",
               "results": [{"snippet": "", **r} for r in results]}
    return ToolMessage(content=json.dumps(content), name="web_search", tool_call_id=call_id,
                       artifact={"images": images or []})


def page_message(url: str, text: str, images: list[dict], call_id: str = "p1") -> ToolMessage:
    content = {"trust": "untrusted_web_content", "notice": "n", "url": url, "text": text, "truncated": False}
    return ToolMessage(content=json.dumps(content), name="fetch_page", tool_call_id=call_id,
                       artifact={"images": images})


def listing_page() -> ToolMessage:
    return page_message(LISTING, LISTING_RAW.replace("![](/images/products/medium/1/a.jpg)", "")
                        .replace("![](/images/products/medium/2/b.jpg)", ""), page_images(LISTING_RAW, LISTING))


def run(*tools: ToolMessage) -> list:
    return [HumanMessage("Find basmati rice suppliers"), *tools]


# --- page_images ---------------------------------------------------------------


def test_page_images_resolve_relative_links_and_note_the_price_that_follows():
    images = page_images(LISTING_RAW, LISTING)

    assert [i["url"] for i in images] == [
        "https://www.webstaurantstore.com/images/products/medium/1/a.jpg",
        "https://www.webstaurantstore.com/images/products/medium/2/b.jpg",
    ]
    assert [i["near_price"] for i in images] == ["61.62", "27.11"]


def test_page_images_skip_logos_icons_svgs_and_plain_http():
    raw = ("![Shop](/brand/logo.svg) ![x](/img/icon-cart.png) ![y](http://cdn.example.com/rice.jpg) "
           "![Rice](https://cdn.example.com/rice.jpg)")

    images = page_images(raw, "https://shop.example.com/rice")

    assert [i["url"] for i in images] == ["https://cdn.example.com/rice.jpg"]


def test_page_images_refuse_private_addresses():
    images = page_images("![a](https://192.168.1.5/a.jpg) ![b](https://localhost/b.jpg)", "https://shop.com/")

    assert images == []


def test_the_providers_first_image_is_kept_as_the_page_preview():
    images = page_images("no images here", PRODUCT, ["https://www.boxncase.com/opengraph-image-x", "https://b.jpg"])

    assert images == [{"url": "https://www.boxncase.com/opengraph-image-x", "alt": "", "near_price": None,
                       "preview": True}]


def test_search_images_accept_urls_or_objects_and_drop_bad_ones():
    images = search_images([{"url": "https://bjs.scene7.com/rice.jpg", "title": "Royal  Basmati"},
                            "https://cdn.faire.com/rice.png", {"title": "no url"}, 42, "javascript:alert(1)"])

    assert images == [{"url": "https://bjs.scene7.com/rice.jpg", "title": "Royal Basmati"},
                      {"url": "https://cdn.faire.com/rice.png", "title": ""}]


# --- build_product_cards ----------------------------------------------------------


def test_card_shows_the_pages_own_price_and_the_photo_next_to_it():
    answer = f"1. WebstaurantStore, {LISTING}: Royal Sella Basmati 20 lb at $27.11 a bag."

    [card] = build_product_cards(answer, run(listing_page()))

    assert card.url == LISTING
    assert card.supplier == "webstaurantstore.com"
    assert card.price == "$27.11/Bag"
    assert card.image_url == "https://www.webstaurantstore.com/images/products/medium/2/b.jpg"


def test_a_price_the_page_does_not_show_is_dropped():
    answer = f"WebstaurantStore ({LISTING}) sells it for $19.99."

    [card] = build_product_cards(answer, run(listing_page()))

    assert card.price is None


def test_links_the_tools_never_returned_get_no_card():
    answer = "Try https://evil.example/rice for $27.11."

    assert build_product_cards(answer, run(listing_page())) == []


def test_no_cards_without_web_tools():
    assert build_product_cards(f"See {LISTING}", [HumanMessage("Rice stock?")]) == []


def test_search_only_result_uses_its_title_snippet_price_and_the_stores_search_photo():
    search = search_message(
        [{"title": "Royal Basmati Rice, 20 lbs | Costco", "url": COSTCO, "snippet": "Now $25.99 delivered"}],
        images=[{"url": "https://i5.walmartimages.com/rice.jpg", "title": "Great Value"},
                {"url": "https://images.costco-static.com/rice.jpg", "title": "Royal"}],
    )

    [card] = build_product_cards(f"- Costco: {COSTCO} — $25.99", run(search))

    assert card.title == "Royal Basmati Rice, 20 lbs | Costco"
    assert card.price == "$25.99"
    assert card.image_url == "https://images.costco-static.com/rice.jpg"


def test_photo_by_alt_text_when_no_price_is_given():
    raw = "![Royal Basmati Rice, 20 lb](https://cdn.boxncase.com/royal.jpg)\n![Jelly beans](https://cdn.boxncase.com/j.jpg)"
    page = page_message(PRODUCT, "# Royal Basmati Rice, 20 lb\n\nWholesale.", page_images(raw, PRODUCT))

    [card] = build_product_cards(f"BoxNCase: {PRODUCT} (price not listed)", run(page))

    assert card.title == "Royal Basmati Rice, 20 lb"
    assert card.price is None
    assert card.image_url == "https://cdn.boxncase.com/royal.jpg"


def test_web_sources_line_and_repeated_links_add_no_cards():
    answer = f"1. {LISTING} $27.11\n2. again {LISTING}\n\nWeb sources (public pages, not verified): {COSTCO}"
    search = search_message([{"title": "Costco", "url": COSTCO}])

    cards = build_product_cards(answer, run(search, listing_page()))

    assert [c.url for c in cards] == [LISTING]


def test_at_most_max_cards():
    urls = [f"https://shop{i}.com/rice" for i in range(MAX_CARDS + 2)]
    search = search_message([{"title": f"Shop {i}", "url": u} for i, u in enumerate(urls)])

    cards = build_product_cards("\n".join(urls), run(search))

    assert len(cards) == MAX_CARDS


def test_results_from_an_earlier_question_do_not_count():
    messages = [HumanMessage("Find rice"), listing_page(), AIMessage("done"), HumanMessage("And oil?")]

    assert build_product_cards(f"{LISTING} $27.11", messages) == []


def test_failed_tool_results_are_ignored():
    failed = ToolMessage(content=json.dumps({"error": "data_unavailable", "detail": "x"}), name="fetch_page",
                         tool_call_id="p1")

    assert build_product_cards(f"{LISTING}", run(failed)) == []


def test_a_price_on_the_lines_under_the_link_counts():
    answer = (f"1. WebstaurantStore ({LISTING})\n- Sella 20 lb: $27.11 a bag\n"
              f"2. Costco ({COSTCO})\n- price not listed")
    search = search_message([{"title": "Costco", "url": COSTCO, "snippet": "Royal rice $25.99"}])

    cards = build_product_cards(answer, run(search, listing_page()))

    assert [(c.url, c.price) for c in cards] == [(LISTING, "$27.11/Bag"), (COSTCO, None)]


def test_one_store_many_products_become_cards_with_the_photo_next_to_each_price():
    answer = ("Basmati rice at WebstaurantStore:\n\n"
              "1. **Royal Basmati Rice - 40 lb** (Item #1)\n   - Price: $61.62/Bag\n"
              "2. Royal Sella Basmati Rice - 20 lb\n   - Price: $27.11/Bag\n"
              "3. Organic Basmati - 25 lb\n   - Price not listed\n\n"
              f"Web sources (public pages, not verified): {LISTING}")

    cards = build_product_cards(answer, run(listing_page()))

    assert [(c.title, c.price, c.image_url.rsplit("/", 1)[-1]) for c in cards] == [
        ("Royal Basmati Rice - 40 lb (Item #1)", "$61.62/Bag", "a.jpg"),
        ("Royal Sella Basmati Rice - 20 lb", "$27.11/Bag", "b.jpg"),
    ]
    assert {c.url for c in cards} == {LISTING}


def test_numbered_items_can_be_checked_against_search_snippets():
    search = search_message([{"title": "Costco", "url": COSTCO, "snippet": "Royal rice $25.99"}])

    [card] = build_product_cards("1. Royal rice\n - $25.99\n2. Other rice\n - $9.99", run(search))

    assert (card.title, card.price, card.url) == ("Royal rice", "$25.99", COSTCO)


def test_the_first_stated_price_wins_even_if_another_page_shows_a_later_one():
    per_ounce = page_message("https://www.webstaurantstore.com/royal-20-lb.html", "Royal 20 lb $0.08/Ounce", [],
                             call_id="p2")
    answer = "1. Royal Sella Basmati Rice - 20 lb\n   - $27.11/Bag ($0.08/Ounce)"

    [card] = build_product_cards(answer, run(per_ounce, listing_page()))

    assert (card.price, card.url) == ("$27.11/Bag", LISTING)


def test_subscription_fees_are_not_product_prices():
    search = search_message([{"title": "SupplyLeader", "url": COSTCO, "snippet": "Plans from $147/month"}])

    [card] = build_product_cards(f"- SupplyLeader {COSTCO}: $147/month", run(search))

    assert card.price is None


def test_products_in_a_markdown_table_become_cards():
    answer = ("**Royal Basmati Rice Options:**\n\n"
              "| Product | Size | Price/Bag |\n|---------|------|-----------|\n"
              "| Royal Basmati Rice | 40 lb | $61.62 |\n"
              "| Royal Sella Basmati Rice | 20 lb | $27.11 |\n")

    cards = build_product_cards(answer, run(listing_page()))

    assert [(c.title, c.price, c.image_url.rsplit("/", 1)[-1]) for c in cards] == [
        ("Royal Basmati Rice", "$61.62/Bag", "a.jpg"),
        ("Royal Sella Basmati Rice", "$27.11/Bag", "b.jpg"),
    ]


def test_bullets_under_bold_headings_become_cards_named_from_the_heading():
    answer = ("**Royal Basmati Rice (White)**\n"
              "- 40 lb bag (Item #1): $61.62/Bag ($0.08/Ounce)\n"
              "**Royal Sella Basmati Rice**\n"
              "- Price: $27.11/Bag\n"
              "**Current Restaurant Stock:** 40,100 grams of rice on hand.\n")

    cards = build_product_cards(answer, run(listing_page()))

    assert [(c.title, c.price) for c in cards] == [
        ("Royal Basmati Rice (White), 40 lb bag (Item #1)", "$61.62/Bag"),
        ("Royal Sella Basmati Rice", "$27.11/Bag"),
    ]


def test_the_same_product_stated_twice_gets_one_card():
    answer = "- Royal Sella 20 lb: $27.11/Bag\n\nSummary: the Sella 20 lb is $27.11/Bag."

    cards = build_product_cards(answer, run(listing_page()))

    assert [c.price for c in cards] == ["$27.11/Bag"]


def test_a_product_page_without_a_price_can_use_its_stores_listing_page():
    product = "https://www.webstaurantstore.com/royal-sella-20-lb/112SELA20.html"
    search = search_message([{"title": "Royal Sella 20 lb", "url": product, "snippet": "Royal Sella rice"}])
    answer = f"- Royal Sella 20 lb ({product}): $27.11/Bag"

    [card] = build_product_cards(answer, run(search, listing_page()))

    assert (card.url, card.price) == (product, "$27.11/Bag")


def test_another_stores_page_never_lends_its_price():
    search = search_message([{"title": "Costco rice", "url": COSTCO, "snippet": "Royal rice"}])

    [card] = build_product_cards(f"- Costco ({COSTCO}): $27.11", run(search, listing_page()))

    assert card.price is None
