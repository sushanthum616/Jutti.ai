import { z } from 'zod';

const key = z.string().min(1);
const count = z.number().int().nonnegative();
const metric = z.object({
  rows: count,
  mae_units: z.number().nonnegative(),
  wape_percent: z.number().nonnegative().nullable(),
});
const scores = z.object({
  rows: count,
  baseline: metric.nullable(),
  model: metric.nullable(),
});
export const takeawaySchema = z.object({
  dataset_kind: z.literal('supplied_takeaway_orders'),
  model_version: z.enum(['takeaway-observed-rf-v1', 'takeaway-horizon-rf-v3']),
  production_ready: z.literal(false),
  // v1: historical evaluation only. v3: research model with a next-7-days forecast
  // on the demo's shifted dates (still not production-ready).
  forecast_status: z.enum(['historical_evaluation_only', 'research_forecast']),
  source_manifest_sha256: z.string().regex(/^[a-f0-9]{64}$/),
  source_rows: count,
  source_items: count,
  source_restaurants: count,
  source_start: key,
  source_end: key,
  training_range: z.tuple([key, key]),
  test_range: z.tuple([key, key]),
  training_rows: count,
  /** v3: the chart series and `test` scores are this many days ahead. */
  series_horizon_days: z.number().int().min(1).max(7).optional(),
  test_all_horizons: scores.optional(),
  test: scores.extend({
    by_item: z.array(
      scores.extend({ restaurant_key: key, menu_item_key: key }),
    ),
  }),
  coverage: z.array(
    z.object({
      restaurant_key: key,
      menu_item_key: key,
      calendar_days: count,
      scored_days: count,
      unknown_label_days: count,
      observed_label_insufficient_history_days: count,
    }),
  ),
  items: z
    .array(
      z.object({
        restaurant_key: key,
        menu_item_key: key,
        name: key,
        validation_days: count,
      }),
    )
    .min(1),
  series: z.array(
    z.object({
      restaurant_key: key,
      menu_item_key: key,
      date: key,
      quantity_observed: z.number().nonnegative().nullable(),
      baseline_prediction: z.number().nonnegative().nullable(),
      model_prediction: z.number().nonnegative().nullable(),
    }),
  ),
  forward: z
    .object({
      origin_date: key,
      source_origin_date: key,
      /** Demo restaurant names as the local demo loader saves them. */
      restaurants: z
        .array(z.object({ restaurant_key: key, name: key }))
        .optional(),
      dates_shifted: z.boolean(),
      rows: z
        .array(
          z.object({
            restaurant_key: key,
            menu_item_key: key,
            date: key,
            weekday: key,
            horizon: z.number().int().min(1).max(7),
            baseline_prediction: z.number().nonnegative(),
            model_prediction: z.number().nonnegative(),
          }),
        )
        .min(1),
    })
    .optional(),
  limitations: z.array(z.string()),
});
