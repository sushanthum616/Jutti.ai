# Live ingredient consumption verification

## Environment checkpoint — September 29, 2026

Application base: `d7040f3` after pulling merged `origin/main`. Verification branch:
`test/live-consumption-verification`. No application code, dependencies or
`AGENTS.md` changes are included.

Reused the previously authorized isolated Mac PostgreSQL 16 demo at
`127.0.0.1:55432`, database `restropilot_dashboard_demo`, with private configuration
under ignored `.cache/dashboard-local/`. No teammate/shared database was accessed.

Preflight found revision `21719c1643d3` and 21 synthetic records across nine
application tables. A private custom-format backup was created outside Git at
`/private/tmp/restropilot-consumption-premigration.dump`; archive listing passed,
but restore was not tested. After inspecting the schema-only migration, applied
`0278b1d6bd85` exclusively to this demo. Every existing record matched the saved
pre-migration values; new `inventory_operations` and `inventory_movements` tables
were empty. No seed, stock backfill, manual schema edits or downgrade was run.

The older revision stated in the database runbook is a historical checkpoint;
current source includes the newer migration. This verification uses the new head.

Independent read-only SQL joined completed orders, their items, current recipes
and ingredients, filtering completion dates in the restaurant timezone. For the
returned synthetic restaurant ID 1 and January 15, 2026, expected usage is:

| Ingredient ID | Name | Exact estimated quantity | Saved unit |
| --- | --- | --- | --- |
| 1 | Rice | 400.0000 | grams |
| 2 | Chickpeas | 200.0000 | grams |
| 3 | Tomato | 100.0000 | grams |

This is a current-recipe estimate, not historical stock consumption. Live browser
verification and the final preservation comparison follow this environment checkpoint.
