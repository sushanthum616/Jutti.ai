# Inventory threshold update — local migration verification

Verified **October 10, 2026**. Owner: Backend / Database.
Milestone **#2A — Inventory Intelligence**, project stage **Week 5**.
Source checkpoint: main `f817bd7`, after migration-plan PR #103 merged.
Branch: `chore/inventory-threshold-update-migration`.

## Result and scope

**Passed:** the existing local PostgreSQL development database was upgraded from
`9eaf31c8d742` to **`54e79c2ab610 (head)`** after private backup, isolated restore,
rehearsal and preservation checks. Independent `alembic current` confirmed the
exact target. No revision was generated, edited or stamped.

All **24 existing application records**, their original fields and all **17 public
ID sequences** retain their original counts, hashes, definitions, ownership/default
bindings and states. There are still **17 application tables**, plus the separate
one-row `alembic_version` metadata table. This migration adds no table or sequence.

This establishes local schema readiness for the merged internal threshold-update
service. It does not execute a threshold update, prove a real new writer command,
activate stock history, switch datasets, expose public writes or close Milestone #2A.
The current demo remains in place. Takeaway dataset inspection, mapping, import,
replacement and retraining remain paused pending the owner's explicit approval.

## Authorization and checked prerequisites

The owner explicitly approved the bounded backup, one owned restore/rehearsal and
conditional development upgrade in the
[migration safety plan](inventory-threshold-update-migration-plan.md). No recovery
restore into development, downgrade, seed/reset, new policy value or service writer
was included. The subsequent narrowly approved correction is recorded below.

An initial connectivity check stopped before backup because Docker was unavailable
inside Ubuntu WSL2 and PostgreSQL TCP was unreachable. After the owner restored
Docker readiness, read-only preflight matched the retained private checkpoint:
parent revision, 24 application records, exact row hashes/schema and 17 sequence
states. The existing Docker PostgreSQL 16 container, loopback binding and cluster
identity were pinned; no replacement Compose project, volume or service was created.
No other development client sessions were observed at the operation gates.

Local settings were read privately from the existing configuration. URL overrides,
routing options, wrong targets and non-loopback peers were rejected. No environment
file, credentials, roles, sandbox or system security setting was changed.

## Private backup and two separately authorized restore attempts

A custom-format archive was created outside all repository/Git paths in a private
per-user backup directory. Directories were mode `700`; archives, helpers and
reports were mode `600` from creation. Archive listing/readability and checksum
passed. The exact archive path and operational evidence remain private; they are
reported to the owner separately, not committed here.

Each owned database had a recorded unique name and confirmed database/owner identity.
Restore used `template0`, one transaction, exit-on-error and no ownership/ACL
restoration. It never used `--clean` or restored over development. The proof covers
local schema/data recoverability within those ownership/ACL exclusions.

### First attempt: comparison stopped; no migration

The first restore preserved all original rows, sequence definitions/bindings/states
and database environment. Strict schema comparison stopped on one additional
CHECK-expression representation difference outside the prior eight reviewed pairs:

`inventory_threshold_configuration_events.ck_threshold_events_outcome`.

Both expressions compare `outcome::text` with the same `created`/`unchanged` text
array. PostgreSQL moved the varchar-to-text conversion from the constructed array
onto each literal. Astra inspected the exact expressions and frozen parent revision
and confirmed equivalent behavior. The eight earlier exceptions predated this
audit-table constraint; no broad normalization was accepted.

No migration ran in the first attempt. Its owned database was deleted, its backup
and diagnostics retained, and development matched its exact original checkpoint.
The owner then explicitly approved adding only this exact ninth pair, rejection
regressions, and **one fresh temporary database** for a new rehearsal.

### Corrected attempt: full restore and rehearsal passed

The new private register retained the original eight exact pairs and added only
the approved audit-outcome pair, keyed to its exact table/constraint/definitions.
Every other snapshot field remains an exact comparison. Changed literals,
operators, bindings, validation/deferral flags and unlisted differences are rejected.

Fresh backup and preflight gates passed. The restored parent matched every original
row/count, catalog field and sequence after only those nine reviewed representation
pairs were applied. Its raw restored snapshot then became the rehearsal baseline;
no normalization was used for subsequent preservation checks.

The owned database `restropilot_seed_test_threshold_update_18d640f1965f` was migrated
only to the exact existing target. Rehearsal precommit/postcommit snapshots and
independent revision checks passed. Its database/owner identity was checked again,
then only that database was deleted; absence and unchanged development were verified
before the development phase. Both authorized temporary databases are deleted.

## Runner qualification and conditional development gate

The private runner pinned Alembic **1.20.0**, installed traversal/context source,
revision/model/configuration source hashes and the restore-pair register.
[Current env.py](../backend/alembic/env.py) opens its own connection, so the runner
did not assume `Config.attributes['connection']` was honored or run a separate CLI
upgrade behind externally held locks.

It used the installed Alembic upgrade-step traversal with an `EnvironmentContext`
configured on one already-begun, pinned connection. Exactly the parent-to-target
step was selected; Alembic managed the version row. No `script.run_env()`, manual
version SQL, stamping or application/Alembic modification was used. The private
interface was qualified in rehearsal against the installed pinned version.

SHARE locks protected the backup baseline; original rows/schema/sequences were
rechecked afterward. ACCESS EXCLUSIVE locks and baseline checks protected each
migration. The same explicit outer transaction object remained active through
DDL and all precommit checks. Bounded connection, lock and statement timeouts
were applied. Quiescence and sequence comparisons supplement locks; table locks
do not prevent direct sequence calls.

Astra reviewed all **five changed/new target CHECK catalog records** against the
frozen migration after rehearsal. Their exact definitions and flags were checksum-
pinned, then required in development both before and after commit. Metadata parity
alone was not treated as proof of CHECK bodies or procedural guards.

Before development, archive checksum, recorded server identity, source pins,
quiescence and the exact original baseline passed again. Development committed
only after original-row/sequence preservation, expected schema delta, constraints,
functions/triggers and legacy semantics passed on that same connection. A fresh
connection independently confirmed the postcommit state and target revision.
No commit uncertainty, data drift or later failure occurred in this successful run.

## Before/after application records

| Table | Before | After |
| --- | ---: | ---: |
| restaurants | 1 | 1 |
| users | 1 | 1 |
| menu_items | 2 | 2 |
| ingredients | 3 | 3 |
| recipe_items | 4 | 4 |
| inventory | 3 | 3 |
| orders | 2 | 2 |
| order_items | 3 | 3 |
| expenses | 2 | 2 |
| inventory_operations | 0 | 0 |
| inventory_movements | 0 | 0 |
| order_cancellations | 0 | 0 |
| user_identity_links | 0 | 0 |
| user_identity_events | 0 | 0 |
| inventory_thresholds | 1 | 1 |
| inventory_threshold_commands | 1 | 1 |
| inventory_threshold_configuration_events | 1 | 1 |
| **Application total** | **24** | **24** |

`alembic_version` retains one row with only its intended revision change.
Comparison projects out only the six added fields, then independently verifies
them. It does not pretend the new-column row representation is identical.

## Schema, evidence and sequence verification

- Existing policies retain identity, exact quantity/unit and scope; their new
  positive non-null revision is baseline `1`, with default `1`.
- Existing initial commands retain key, fingerprint, input and timestamp; new
  expected-policy-ID/revision fields are nullable and both `NULL`.
- Original events retain every old field; logical legacy evidence version is
  `1`, with both new revision snapshots `NULL`. Future event default is `2`.
- Exact canonical initial-command binding and historical result validation passed
  through pure validators; no configuration/update service was invoked.
- Current metadata parity passed for types, server defaults and structural rules.
  Existing columns, FK/PK/unique rules and indexes are preserved; only the planned
  columns and CHECK replacements/additions differ from the parent.
- Both original UPDATE/DELETE immutability guards retain their enabled state,
  attachments and definitions. Their runtime rejection behavior was not exercised
  against these populated databases. The new BEFORE INSERT guard is enabled and
  its exact function body, attachment and event mask match the migration.
- All sequence definitions, qualified ownership/default bindings, `last_value`
  and `is_called` match. Consistency with maximum IDs was checked read-only;
  no `nextval`, `setval` or probe insert was performed.
- Original stock quantities/timestamps, recipes, prices, order attribution, actor
  activity and all other business fields match. Stock operation/movement tables
  remain empty; schema readiness does not initialize the development ledger.

## Verification evidence and remaining work

The original 39 private verifier tests were extended with 27 focused audit-pair
rejection cases: **66 synthetic checks passed**. These are operational-verifier
tests, not new backend feature tests or proof of ML data.

Fresh database-free schema, compatibility, model, migration-source and service
checks: **179 passed in 1.31 seconds**. Both database URL overrides were unset;
this selection does not open PostgreSQL. Document source links and whitespace
were checked before commit.

Astra pre-plan/source review required operative retained-target identity and
precommit/postcommit enforcement of reviewed CHECK definitions. Both corrections
were incorporated before migration. Astra reviewed the isolated evidence and exact
checks before development, then the final saved evidence, finding no remaining
blockers. The primary agent performed the database operations; Astra's final review
used saved evidence rather than an independent database execution.

Earlier **449 targeted / 4,718 full backend tests** and merged PostgreSQL CI belong
to the threshold execution checkpoint. They are not rerun on the populated restore
or development database. Destructive empty-scratch pytest fixtures were never
pointed at either database. Backup, restore, live schema and preservation evidence
is separate from those historical feature test totals.

No source models, migration files, dependencies, frontend, ML, agents, authentication,
AWS, protected progress tracker or presentation files changed. Private archives,
helpers, row hashes and reports remain outside Git. No credentials or raw rows are
included in this document.

**Single recommended next backend task:** review this verification PR and its
quality checks. After that checkpoint, a separately scoped **read-only API check
against the unchanged demo** can confirm local application readiness without any
threshold command or dataset change. Further writes, policy values, recovery,
consumer acceptance and overall Milestone #2A closure require their own scope.

## Sources

- [Approved migration plan](inventory-threshold-update-migration-plan.md).
- [Existing target revision](../backend/alembic/versions/54e79c2ab610_add_threshold_update_foundation.py).
- [Update execution contract](inventory-threshold-update-contract.md).
- [Previous migration checkpoint](inventory-threshold-migration-verification.md).
- [Legacy/persistence verification](../backend/tests/test_inventory_threshold_update_postgres.py).
