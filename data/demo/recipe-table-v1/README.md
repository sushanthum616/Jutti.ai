# Demo recipe table v1 (illustrative)

Per-portion ingredient amounts for the 21 dishes behind the 39 forecast menu items
(`takeaway-active-rf-v2` / `takeaway-horizon-rf-v3` selection). It lets the demo
turn a dish forecast into ingredient needs. **This is authored demo data, not a
real restaurant's recipe book.** The source takeaway files contain no recipes.

## Files

| File | Rows | One row is |
| --- | ---: | --- |
| `ingredients.csv` | 27 | An ingredient: key, name, unit (`g`), category |
| `dishes.csv` | 21 | A dish: portion description and its reference recipe, if any |
| `recipes.csv` | 104 | One ingredient of one dish, in grams per portion |
| `menu_item_mapping.csv` | 39 | A forecast menu item (restaurant + source item key) mapped to a dish |

Name variants share a dish: "Onion Bhajee" and "Onion Bhaji" map to `onion_bhaji`;
"Plain Naan" and "Naan" map to `plain_naan`. The structure matches the backend's
`Ingredient` (name, unit) and `RecipeItem` (quantity per menu item) models, but
nothing here is loaded into the database.

## Ingredient prices (`ingredient_prices.csv`, 13 rows)

Prices are 2019 average UK retail prices (the twelve 2019 months averaged) from
the ONS shopping prices comparison tool data download (January 2018 to January
2025, Office for National Statistics, Open Government Licence), converted to GBP
per kg. 2019 matches the period of the replayed sales data. Each row records the
ONS item ID, description, pack size and any pack-size assumption.

- `direct`: ONS has the item (for example chicken breast, onions, basmati rice).
- `proxy`: the closest ONS item is used and named (beef mince for lamb mince,
  self-raising flour for plain and chapati flour, a dried fruit pack for sultanas).
- The other 14 ingredients have no reasonable ONS match (for example spices, ghee,
  oil, gram flour, yoghurt sold per pot, papadums) and are left unpriced rather
  than estimated. Costs are therefore partial.

Retail prices are higher than restaurant wholesale prices, so costs are an upper
indication, not a supplier quote.

## How quantities were set

- **Ingredient lists** for 15 dishes were checked against a reference recipe in the
  [6000+ Indian Food Recipes Dataset](https://data.mendeley.com/datasets/xsphgmmh7b/1)
  (Kanishka Jain, Mendeley Data, 2020, DOI 10.17632/xsphgmmh7b.1, CC BY 4.0;
  recipes from Archana's Kitchen). `dishes.csv` gives each reference's `Srno` and
  how this version differs. The dataset itself is not copied into this repository.
- **Six dishes have no reference** (British curry-house dishes such as Bombay Aloo
  and Peshwari Naan, plain rice, and bought-in items such as papadums and mango
  chutney).
- **All gram amounts were set by the team** for typical UK takeaway portions. The
  reference recipes are home recipes for 2-12 servings in cups and spoons, so
  their amounts were not converted directly. Trace ingredients (salt, yeast,
  whole spices) are left out; ground spices are one `curry_spice_mix` ingredient.
  Oil, cream and ghee are in grams.

## Coverage

The 39 menu items were about 58-60% of each restaurant's recorded 2018 units but
only about 37-41% of recorded sales amount, because many higher-priced mains sell
less often and are not in the forecast set. Ingredient needs computed from this
table cover those 39 items only, not the whole menu.

## Use

```sh
python -m ml.src.data.recipe_table --output-dir ml/reports/ingredient-requirements-v1
```

This validates the table and multiplies `forward_forecast.csv` (v3) by grams per
portion, giving expected ingredient amounts per restaurant and day plus a summary
for the forecast Saturday. Amounts are expected values from the forecast, with no
safety margin or waste allowance.
