"""Reconcile supplied takeaway CSVs without inventing sales or deleting evidence."""

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

DATASET_VERSION = "indian-takeaway-clean-v1"
ORDER_FIELDS = [
    "Order Date",
    "Item Name",
    "Quantity",
    "Product Price",
    "Total products",
]
MASTER_FIELDS = [
    "dataset_version",
    "restaurant_key",
    "order_key",
    "menu_item_key",
    "source_line_key",
    "source_file",
    "source_row_number",
    "source_order_id",
    "order_datetime",
    "order_date",
    "item_name",
    "item_name_key",
    "quantity",
    "order_unit_price",
    "line_amount",
    "catalog_unit_price",
    "catalog_match_status",
    "catalog_price_differs",
    "source_total_products",
    "observed_order_line_count",
    "observed_order_quantity",
    "declared_total_matches_line_count",
    "declared_total_matches_quantity",
    "exact_duplicate_group_size",
    "exact_duplicate_occurrence",
    "quality_flags",
    "raw_order_number",
    "raw_order_id",
    "raw_order_date",
    "raw_item_name",
    "raw_quantity",
    "raw_order_product_price",
    "raw_total_products",
    "catalog_source_file",
    "catalog_source_row_number",
    "raw_catalog_item_name",
    "raw_catalog_product_price",
]


def normalize_name(value):
    """Normalize cosmetic differences only; preserve punctuation and dish variants."""
    return " ".join(unicodedata.normalize("NFKC", value).split())


def item_key(restaurant, name):
    return f"{restaurant}:item:{hashlib.sha256(name.encode()).hexdigest()[:16]}"


def positive_int(value):
    if re.fullmatch(r"[0-9]+", value.strip()):
        number = int(value)
        if 0 < number <= 2147483647:
            return number
    return None


def price_minor(value):
    try:
        amount = Decimal(value.strip())
        minor = amount * 100
        if amount.is_finite() and amount >= 0 and minor == minor.to_integral_value():
            return int(minor)
    except (InvalidOperation, ValueError):
        pass
    return None


def money(minor):
    return "" if minor is None else f"{minor // 100}.{minor % 100:02d}"


def parse_date(value):
    value = value.strip()
    if not re.fullmatch(r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}", value):
        return None
    try:
        # Source has no UTC offset. Attaching a guessed timezone would change meaning.
        return datetime.strptime(value, "%d/%m/%Y %H:%M")  # noqa: DTZ007
    except ValueError:
        return None


def read_source(path, required):
    raw = path.read_bytes()
    # newline='' preserves quoted CSV content, including embedded newlines.
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if set(reader.fieldnames or []) != set(required):
            raise ValueError(f"Unexpected columns in {path.name}: {reader.fieldnames}")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Malformed CSV row in {path.name}; no rows silently skipped")
    return rows, {
        "file": path.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "rows": len(rows),
        "columns": reader.fieldnames,
    }


def write_csv(path, rows, fields=None):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=fields or list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: str(v).lower() if isinstance(v, bool) else v
                    for k, v in row.items()
                }
            )


def write_json(path, obj):
    path.write_text(
        json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def clean_dataset(source_dir, output_dir):
    """Write a new, versioned delivery; refuse overwriting any existing output."""
    source_dir, output_dir = Path(source_dir), Path(output_dir)
    if output_dir.exists():
        raise FileExistsError(f"Choose a new output directory: {output_dir}")
    master, products, sources, stats, calendar, coverage = [], [], [], [], [], []
    daily = defaultdict(
        lambda: {"quantity": 0, "amount": 0, "lines": 0, "orders": set(), "flagged": 0}
    )
    for rid in (1, 2):
        restaurant = f"takeaway_r{rid}"
        order_id_field = "Order Number" if rid == 1 else "Order ID"
        orders, metadata = read_source(
            source_dir / f"restaurant-{rid}-orders.csv", [order_id_field, *ORDER_FIELDS]
        )
        sources.append(metadata)
        catalog, metadata = read_source(
            source_dir / f"restaurant-{rid}-products-price.csv",
            ["Item Name", "Product Price"],
        )
        sources.append(metadata)
        catalog_by_key = {}
        for index, raw in enumerate(catalog, 2):
            name = normalize_name(raw["Item Name"])
            key = name.casefold()
            if not key or key in catalog_by_key:
                raise ValueError(
                    f"Ambiguous/blank catalog key in restaurant {rid}: {key}"
                )
            catalog_by_key[key] = {
                "dataset_version": DATASET_VERSION,
                "restaurant_key": restaurant,
                "menu_item_key": item_key(restaurant, key),
                "item_name": name,
                "item_name_key": key,
                "catalog_unit_price": money(price_minor(raw["Product Price"])),
                "catalog_source_file": metadata["file"],
                "catalog_source_row_number": index,
                "raw_catalog_item_name": raw["Item Name"],
                "raw_catalog_product_price": raw["Product Price"],
                "catalog_price_valid": price_minor(raw["Product Price"]) is not None,
                "order_line_count": 0,
            }
        fingerprints = [
            tuple(row[k] for k in [order_id_field, *ORDER_FIELDS]) for row in orders
        ]
        duplicates = Counter(fingerprints)
        seen = Counter()
        groups = defaultdict(list)
        quantities = defaultdict(int)
        order_dates, order_totals = defaultdict(set), defaultdict(set)
        for index, raw in enumerate(orders, 2):
            # Invalid IDs retain distinct evidence keys; never merge unknown orders.
            order_id = positive_int(raw[order_id_field])
            oid = str(order_id) if order_id is not None else f"invalid_row_{index}"
            groups[oid].append(index)
            q = positive_int(raw["Quantity"])
            if q is not None:
                quantities[oid] += q
            order_dates[oid].add(raw["Order Date"].strip())
            order_totals[oid].add(raw["Total products"].strip())
        day_counts = Counter()
        item_days = defaultdict(set)
        item_units = Counter()
        local = []
        for index, (raw, fingerprint) in enumerate(
            zip(orders, fingerprints, strict=True), 2
        ):
            seen[fingerprint] += 1
            clean_name = normalize_name(raw["Item Name"])
            name_key = clean_name.casefold()
            catalog_row = catalog_by_key.get(name_key)
            order_id = positive_int(raw[order_id_field])
            oid = str(order_id) if order_id is not None else f"invalid_row_{index}"
            q, p = positive_int(raw["Quantity"]), price_minor(raw["Product Price"])
            total, stamp = (
                positive_int(raw["Total products"]),
                parse_date(raw["Order Date"]),
            )
            flags = []
            for condition, label in [
                (order_id is None, "invalid_order_id"),
                (not name_key, "missing_item_name"),
                (q is None, "invalid_quantity"),
                (p is None, "invalid_order_price"),
                (stamp is None, "invalid_order_date"),
                (total is None, "invalid_total_products"),
                (catalog_row is None, "catalog_unmatched"),
                (duplicates[fingerprint] > 1, "exact_duplicate_candidate"),
                (
                    len(order_dates[oid]) > 1 or len(order_totals[oid]) > 1,
                    "order_metadata_conflict",
                ),
                (
                    total is not None and total != len(groups[oid]),
                    "declared_total_line_count_mismatch",
                ),
            ]:
                if condition:
                    flags.append(label)
            if catalog_row and not catalog_row["catalog_price_valid"]:
                flags.append("invalid_catalog_price")
            if catalog_row:
                catalog_row["order_line_count"] += 1
            key = item_key(restaurant, name_key)
            date = stamp.date().isoformat() if stamp else ""
            amount = p * q if p is not None and q is not None else None
            row = dict(zip(MASTER_FIELDS, [""] * len(MASTER_FIELDS), strict=True))
            row.update(
                {
                    "dataset_version": DATASET_VERSION,
                    "restaurant_key": restaurant,
                    "order_key": f"{restaurant}:order:{oid}",
                    "menu_item_key": key,
                    "source_line_key": f"{restaurant}:line:{index}",
                    "source_file": f"restaurant-{rid}-orders.csv",
                    "source_row_number": index,
                    "source_order_id": str(order_id) if order_id is not None else "",
                    "order_datetime": stamp.isoformat(timespec="minutes")
                    if stamp
                    else "",
                    "order_date": date,
                    "item_name": catalog_row["item_name"]
                    if catalog_row
                    else clean_name,
                    "item_name_key": name_key,
                    "quantity": q,
                    "order_unit_price": money(p),
                    "line_amount": money(amount),
                    "catalog_unit_price": catalog_row["catalog_unit_price"]
                    if catalog_row
                    else "",
                    "catalog_match_status": "matched" if catalog_row else "unmatched",
                    "catalog_price_differs": p
                    != price_minor(catalog_row["raw_catalog_product_price"])
                    if catalog_row
                    and p is not None
                    and catalog_row["catalog_price_valid"]
                    else "",
                    "source_total_products": total,
                    "observed_order_line_count": len(groups[oid]),
                    "observed_order_quantity": quantities[oid],
                    "declared_total_matches_line_count": total == len(groups[oid])
                    if total is not None
                    else "",
                    "declared_total_matches_quantity": total == quantities[oid]
                    if total is not None
                    else "",
                    "exact_duplicate_group_size": duplicates[fingerprint],
                    "exact_duplicate_occurrence": seen[fingerprint],
                    "quality_flags": ";".join(flags),
                    "raw_order_number": raw.get("Order Number", ""),
                    "raw_order_id": raw.get("Order ID", ""),
                    "raw_order_date": raw["Order Date"],
                    "raw_item_name": raw["Item Name"],
                    "raw_quantity": raw["Quantity"],
                    "raw_order_product_price": raw["Product Price"],
                    "raw_total_products": raw["Total products"],
                }
            )
            if catalog_row:
                for field in [
                    "catalog_source_file",
                    "catalog_source_row_number",
                    "raw_catalog_item_name",
                    "raw_catalog_product_price",
                ]:
                    row[field] = catalog_row[field]
            local.append(row)
            if stamp:
                day_counts[date] += 1
            if stamp and q is not None and name_key and order_id is not None:
                item_days[key].add(date)
                item_units[key] += q
                bucket = daily[(restaurant, key, date)]
                bucket["quantity"] += q
                bucket["amount"] = (
                    None
                    if amount is None or bucket["amount"] is None
                    else bucket["amount"] + amount
                )
                bucket["lines"] += 1
                bucket["orders"].add(row["order_key"])
                bucket["flagged"] += bool(flags)
        master.extend(local)
        products.extend(catalog_by_key.values())
        if day_counts:
            start, end = min(day_counts), max(day_counts)
            current = datetime.fromisoformat(start).date()
            while current.isoformat() <= end:
                day = current.isoformat()
                calendar.append(
                    {
                        "restaurant_key": restaurant,
                        "date": day,
                        "observed_order_line_count": day_counts[day],
                        "record_status": "records_present"
                        if day_counts[day]
                        else "no_records_unknown",
                        "completeness": "unknown",
                        "closure_status": "unknown",
                    }
                )
                current += timedelta(days=1)
        else:
            start, end = "", ""
        for key, days in sorted(item_days.items()):
            first, last = min(days), max(days)
            span = (
                datetime.fromisoformat(last) - datetime.fromisoformat(first)
            ).days + 1
            longest = run = 0
            previous = None
            for day in sorted(days):
                value = datetime.fromisoformat(day).date()
                run = run + 1 if previous and (value - previous).days == 1 else 1
                longest, previous = max(longest, run), value
            coverage.append(
                {
                    "restaurant_key": restaurant,
                    "menu_item_key": key,
                    "first_observed_date": first,
                    "last_observed_date": last,
                    "observed_days": len(days),
                    "days_without_records_within_observed_span": span - len(days),
                    "longest_consecutive_observed_days": longest,
                    "quantity_observed": item_units[key],
                    "availability": "unknown",
                    "completeness": "unknown",
                }
            )
        flag_counts = Counter(
            flag for row in local for flag in row["quality_flags"].split(";") if flag
        )
        stats.append(
            {
                "restaurant_key": restaurant,
                "input_order_rows": len(orders),
                "output_order_rows": len(local),
                "orders": len(groups),
                "catalog_rows": len(catalog),
                "source_item_names": len({r["Item Name"] for r in orders}),
                "normalized_item_keys": len({r["item_name_key"] for r in local}),
                "case_or_spacing_names_standardized_rows": sum(
                    r["raw_item_name"] != r["item_name"] for r in local
                ),
                "catalog_unmatched_order_rows": sum(
                    r["catalog_match_status"] == "unmatched" for r in local
                ),
                "catalog_only_rows": sum(
                    p["order_line_count"] == 0 for p in catalog_by_key.values()
                ),
                "exact_duplicate_excess_retained": sum(
                    n - 1 for n in duplicates.values()
                ),
                "catalog_price_difference_rows": sum(
                    r["catalog_price_differs"] is True for r in local
                ),
                "orders_with_declared_total_line_count_mismatch": len(
                    {
                        r["order_key"]
                        for r in local
                        if r["declared_total_matches_line_count"] is False
                    }
                ),
                "first_date": start,
                "last_date": end,
                "observed_days": len(day_counts),
                "days_without_any_records": sum(
                    r["record_status"] == "no_records_unknown"
                    for r in calendar
                    if r["restaurant_key"] == restaurant
                ),
                "quantity_observed": sum(
                    positive_int(r["Quantity"]) or 0 for r in orders
                ),
                "line_amount": money(
                    sum(
                        price_minor(r["Product Price"]) * positive_int(r["Quantity"])
                        for r in orders
                        if price_minor(r["Product Price"]) is not None
                        and positive_int(r["Quantity"]) is not None
                    )
                ),
                "quality_flag_rows": dict(flag_counts),
            }
        )

    # No join multiplication or implicit cross-restaurant mapping is allowed.
    assert len(master) == sum(s["input_order_rows"] for s in stats)
    assert len({r["source_line_key"] for r in master}) == len(master)
    item_pairs = {
        (r["restaurant_key"], r["item_name_key"]): r["menu_item_key"] for r in master
    }
    assert len(set(item_pairs.values())) == len(item_pairs), "Item hash collision"
    master.sort(
        key=lambda r: (
            r["restaurant_key"],
            r["order_datetime"],
            r["source_order_id"],
            r["source_row_number"],
        )
    )
    products.sort(key=lambda r: (r["restaurant_key"], r["item_name_key"]))
    observed = [
        {
            "restaurant_key": restaurant,
            "menu_item_key": key,
            "date": day,
            "quantity_observed": values["quantity"],
            "line_amount_observed": money(values["amount"]),
            "source_line_count": values["lines"],
            "order_count": len(values["orders"]),
            "flagged_source_line_count": values["flagged"],
            "date_basis": "source_order_date",
            "completion_status": "unknown",
            "completeness": "unknown",
        }
        for (restaurant, key, day), values in sorted(daily.items())
    ]
    report = {
        "dataset_version": DATASET_VERSION,
        "restaurants": stats,
        "order_rows_preserved": len(master),
        "catalog_rows_preserved": len(products),
        "daily_observed_rows": len(observed),
        "source_files": sources,
        "row_deletions": 0,
        "zero_sales_imputations": 0,
        "ready_for_clean_transaction_analysis": True,
        "ready_for_existing_completed_daily_sales_training_contract": False,
        "limitations": [
            "Order timestamps are not completed_at; order status is absent.",
            "Dates are parsed day-first and remain timezone-naive; timezone/currency are not encoded in the source.",
            "Daily source completeness, closures and item availability are unknown. Missing rows are not zero sales.",
            "Identical source lines lack line IDs and may be legitimate repeats; retained and flagged, not deduplicated.",
            "Total products is preserved as an order-level source attribute; it is not a per-line quantity or an established completeness guarantee.",
            "Catalogue prices have no effective dates; historical order prices are not replaced or used to invent historical discounts.",
            "Source restaurant/item keys are not development database IDs; a reviewed mapping is still required.",
            "No verified recipe amounts, stock, costs, waste, order completion or current-date demand is supplied by these files.",
        ],
    }
    output_dir.mkdir(parents=True)
    write_csv(output_dir / "restaurant_orders_clean.csv", master, MASTER_FIELDS)
    write_csv(output_dir / "restaurant_products_clean.csv", products)
    write_csv(output_dir / "daily_item_sales_observed.csv", observed)
    write_csv(output_dir / "restaurant_date_coverage.csv", calendar)
    write_csv(output_dir / "item_coverage.csv", coverage)
    write_json(output_dir / "validation_report.json", report)
    write_json(
        output_dir / "manifest.json",
        {
            "dataset_version": DATASET_VERSION,
            "sources": sources,
            "source_dataset": "https://www.kaggle.com/datasets/henslersoftware/19560-indian-takeaway-orders",
            "provenance": "User-supplied files; publisher describes transactions from two London Indian takeaways. Not independently authenticated.",
            "distribution": "Data files © Original Authors; generated data stays local, not committed or published.",
            "join": "Concatenate restaurant-scoped order lines, then many-to-one left join on restaurant and NFKC/whitespace/casefold item name; validate unique catalogue keys.",
            "timestamp_format": "%d/%m/%Y %H:%M",
            "timezone": None,
            "currency": None,
            "null_encoding": "Empty CSV field; not zero",
            "serialization": "UTF-8, LF, standard CSV quoting",
            "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        },
    )
    dictionary = []
    for field in MASTER_FIELDS:
        dictionary.append({"column": field, "meaning": column_meaning(field)})
    write_csv(output_dir / "data_dictionary.csv", dictionary)
    summary = [
        "# Clean Indian takeaway dataset",
        "",
        f"Main file: restaurant_orders_clean.csv — {len(master):,} order lines, {len(MASTER_FIELDS)} columns.",
        f"All order lines and all {len(products)} catalogue records are preserved. No source file was modified.",
        "",
        "## Restaurant reconciliation",
        "",
        "| Restaurant | Lines | Orders | Catalogue items | Dates | Missing calendar days | Duplicate excess retained |",
        "| --- | ---: | ---: | ---: | --- | ---: | ---: |",
    ]
    for s in stats:
        summary.append(
            f"| {s['restaurant_key']} | {s['output_order_rows']:,} | {s['orders']:,} | {s['catalog_rows']} | {s['first_date']} to {s['last_date']} | {s['days_without_any_records']} | {s['exact_duplicate_excess_retained']} |"
        )
    summary += [
        "",
        "## What was cleaned",
        "",
        "Unified Order Number/Order ID, parsed day-first dates to ISO format, normalized cosmetic item-name differences against the restaurant's own catalogue, added isolated source keys, and calculated exact line amounts from historical prices. Every original column value remains in raw_* columns. Catalogues are also supplied separately, including any catalogue-only rows.",
        "",
        "Duplicate candidates, declared-total mismatches and price differences are visible flags. They do not authorize deletion or replacement. Do not sum observed_order_quantity, observed_order_line_count or source_total_products down the line table: they repeat per order. Sum quantity or line_amount instead.",
        "",
        "## Files",
        "",
        "- restaurant_orders_clean.csv: the main merged, standardized dataset, one record per source order line.",
        "- restaurant_products_clean.csv: all catalogue records and source values.",
        "- daily_item_sales_observed.csv: sums of recorded quantities on observed dates only; not finalized completed sales or a zero-filled training panel.",
        "- restaurant_date_coverage.csv and item_coverage.csv: missing-record diagnostics, not closure/availability evidence.",
        "- data_dictionary.csv, manifest.json, validation_report.json and SHA256SUMS: definitions, provenance and reconciliation.",
        "",
        "## Readiness",
        "",
        "Ready for transaction analysis and development of an ingestion adapter. Not yet compatible with the project's completed-sales ML contract without explicit source-policy and coverage decisions. No database changes or model retraining were performed.",
        "",
        *[f"- {item}" for item in report["limitations"]],
        "",
        "Next: confirm order-date versus completion-date policy, source completeness/item availability and duplicate treatment; establish a separate database mapping; then design a chronological training experiment. Do not relabel these sources as the earlier synthetic restaurant.",
    ]
    (output_dir / "README.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    checksums = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}"
        for p in sorted(output_dir.iterdir())
    ]
    (output_dir / "SHA256SUMS").write_text(
        "\n".join(checksums) + "\n", encoding="utf-8"
    )
    with ZipFile(
        output_dir / "clean_takeaway_dataset.zip", "w", ZIP_DEFLATED
    ) as archive:
        for path in sorted(output_dir.iterdir()):
            if path.suffix != ".zip":
                archive.write(path, path.name)
    return report


def column_meaning(field):
    meanings = {
        "quantity": "Positive whole quantity recorded on this source order line; duplicates retained.",
        "order_datetime": "ISO source order timestamp, day-first parsed; timezone unknown, not completed_at.",
        "order_date": "Calendar date from source order timestamp; no timezone conversion.",
        "order_unit_price": "Historical source order price, exact two-decimal string; currency not supplied.",
        "line_amount": "quantity × historical order_unit_price; exact arithmetic, not net settled revenue.",
        "catalog_unit_price": "Separate catalogue reference price with no effective date; never used to overwrite a sale price.",
        "restaurant_key": "Isolated source namespace takeaway_r1/r2, not a database ID.",
        "menu_item_key": "Restaurant-scoped SHA-256-derived name key; not a database ID. Punctuation/variants retained.",
        "order_key": "Restaurant plus source order ID; invalid IDs use distinct row keys.",
        "item_name": "Catalogue display spelling where matched; raw original retained.",
        "item_name_key": "NFKC, collapsed whitespace, casefold only. No fuzzy/spelling/variant consolidation.",
        "source_total_products": "Preserved order-level Total products; not an additive line quantity.",
        "observed_order_line_count": "Count of retained source rows in this order; repeats on each line.",
        "observed_order_quantity": "Sum of parseable source quantities in the order; repeats on each line.",
        "declared_total_matches_line_count": "Diagnostic comparison only, not a completeness guarantee.",
        "declared_total_matches_quantity": "Diagnostic comparison only; meaning of Total products is unconfirmed.",
        "catalog_price_differs": "Historical price differs from reference catalogue; not necessarily an error/discount.",
        "exact_duplicate_group_size": "Number of fully identical raw order rows within the same restaurant.",
        "exact_duplicate_occurrence": "Occurrence number in source order; >1 indicates ambiguous excess, not proven erroneous.",
        "quality_flags": "Semicolon-separated diagnostics; no automatic deletion or imputation.",
        "catalog_match_status": "matched/unmatched under validated many-to-one join.",
        "source_line_key": "Unique restaurant and logical source row key, including header offset.",
        "source_row_number": "Logical CSV record number with header numbered 1; stable audit reference.",
        "source_order_id": "Unified positive Order Number / Order ID, never globally unique across restaurants.",
        "dataset_version": "Version of cleaning contract, not proof of real-world source completeness.",
        "source_file": "Original order CSV basename.",
        "catalog_source_file": "Original product-price CSV basename.",
        "catalog_source_row_number": "Logical catalogue CSV record number, header numbered 1.",
    }
    if field.startswith("raw_"):
        return "Unchanged original CSV cell value. Order Number and Order ID use separate columns; the other source's field is blank."
    return meanings[field]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = clean_dataset(args.source_dir, args.output_dir)
    print(
        json.dumps(
            {
                "output_dir": str(args.output_dir),
                "rows": result["order_rows_preserved"],
                "restaurants": result["restaurants"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
