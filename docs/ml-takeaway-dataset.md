# Supplied takeaway dataset: cleaning and delivery

The four supplied restaurant order and product-price CSVs are reconciled into
one transaction table. The cleaning step preserves every source order line and
every original column value. It does not import data into the development
database, change the existing synthetic fixtures, or retrain existing models.

## Reproduce locally

From the repository root, with the ML Python environment available:

```sh
.venv/bin/python -m ml.src.data.clean_takeaway \
  /Users/swagat/Desktop/Datasets \
  --output-dir ml/reports/indian-takeaway-clean-v1
```

The input directory must contain `restaurant-1-orders.csv`,
`restaurant-1-products-price.csv`, `restaurant-2-orders.csv`, and
`restaurant-2-products-price.csv`. Choose a new output directory for another
run; the cleaner refuses to overwrite an existing delivery.

Generated data stays under the ignored `ml/reports/` directory. The source
listing identifies the data files as copyrighted by their original authors;
the supplied files and derived delivery are not committed or published. The
repository contains the cleaning code, invented test fixtures, and this guide.

## Verified result for the supplied files

| Restaurant namespace | Order lines | Orders | Catalogue items | Recorded date range |
| --- | ---: | ---: | ---: | --- |
| `takeaway_r1` | 74,818 | 13,397 | 248 | 2015-09-01–2019-08-03 |
| `takeaway_r2` | 119,183 | 19,658 | 302 | 2015-12-16–2019-08-03 |
| Total | 194,001 | 33,055 | 550 | |

- The merged table has **37 columns** and retains **241,885 recorded units**.
- All order lines match exactly one entry in their own restaurant's catalogue
  after cosmetic name normalization. There is no join multiplication.
- Catalogue display spelling standardizes 765 order-line names. Matching uses
  Unicode normalization, whitespace normalization, and case folding; it does
  not combine different dish variants or use approximate name matching.
- The 275 excess identical rows remain in the table with duplicate-candidate
  flags. Without source line IDs, their removal would risk deleting legitimate
  repeated order items.
- Historical order prices differ from catalogue prices on 1,631 lines. Both
  values remain separate; neither is treated as an automatic correction.
- `Total products` differs from observed line count for 276 orders. Both the
  declared value and calculated counts are retained as diagnostics.
- There are 226 and 207 calendar days without any records in restaurants 1 and
  2 respectively. These days are marked unknown, not converted into zero sales.

## Delivery files

| File | Purpose |
| --- | --- |
| `restaurant_orders_clean.csv` | Main merged dataset: one row per source order line, cleaned fields plus original `raw_*` values. |
| `restaurant_products_clean.csv` | All 550 catalogue entries with separate source references and order-line counts. |
| `daily_item_sales_observed.csv` | 100,956 observed item/date totals; includes flagged lines, with flagged-line counts. |
| `restaurant_date_coverage.csv` | Calendar coverage within each restaurant's observed date range. |
| `item_coverage.csv` | Item-level observed spans, gaps and longest consecutive runs. |
| `data_dictionary.csv` | Definitions for all 37 main-table columns. |
| `validation_report.json` | Counts, quality findings and readiness limitations. |
| `manifest.json` | Source filenames, source and cleaner hashes, join rules and provenance. |
| `SHA256SUMS` | SHA-256 checksums for the individual delivery files, excluding this checksum file and the ZIP. |
| `README.md` | Cleaning decisions and usage notes included in the delivery. |
| `clean_takeaway_dataset.zip` | Complete local package, including the checksum file. |

Sum `quantity` or `line_amount` for transaction totals. Do not sum
`source_total_products`, `observed_order_quantity`, or `observed_order_line_count`
across the line table: these order-level attributes repeat on each order line.
Line amounts use exact decimal arithmetic and historical unit prices; they are
not verified net revenue. Currency is unspecified in the supplied files.

## Project readiness and next ML step

The result is ready for transaction analysis. It is **not yet a direct input to
the existing completed-sales forecasting contract**:

1. The files provide order dates, not completion timestamps or order status.
   Agree on a separate experiment using recorded order quantities, or obtain
   completion evidence before interpreting them as completed sales.
2. Confirm completeness and item availability before filling any missing day
   with zero. The coverage files only show where records are absent.
3. Decide how ambiguous duplicate lines should affect the experiment. They
   remain included in the supplied daily totals; no silent deduplication occurs.
4. Keep the source restaurant/item keys separate from development database IDs.
   Any import requires a reviewed mapping and verified recipe/stock data.
5. Design a separate chronological training/evaluation experiment once these
   policies are agreed. The historical 2015–2019 records alone do not establish
   current forecasting readiness.

Dates are parsed explicitly as day/month/year and kept without a timezone;
neither timezone nor currency is inferred from the cuisine or filenames.

## Validation

The seven cleaner tests cover row/column preservation, scoped identities,
catalogue ambiguity, invalid values, non-fuzzy joins, missing-day handling,
deterministic CSVs, checksums, ZIP integrity and overwrite protection. The full
ML suite passes with 88 tests; lint and formatting checks also pass.

The actual delivery was independently reconciled against every original order
and catalogue record, including raw cells, dates, quantities, historical prices,
catalogue prices, daily totals and source hashes. The ZIP contents and delivery
checksums were verified. Source files and existing model artifacts were not
modified.
