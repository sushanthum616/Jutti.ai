# Inventory threshold update — local migration safety plan

Prepared **October 10, 2026** against main `64c7feb` after merged PR #102.
Milestone **#2A — Inventory Intelligence**; project stage **Week 5**.
Status: **proposal for an explicitly authorized local migration checkpoint**.
This document performs no database operation and grants no migration permission.
Protected progress/presentation files and the original dirty checkout remain untouched.

## Purpose, scope and approval boundary

Bring the existing local development schema to the prerequisite of the merged
[internal update executor](inventory-threshold-update-contract.md), preserving
all existing records and retained initial-configuration evidence. This is schema
readiness, not a real threshold update, consumer acceptance or milestone closure.

Proposed existing revision: **`9eaf31c8d742 → 54e79c2ab610`**.
Do not use an unbounded `upgrade head`: the target is this single reviewed revision.
No migration generation, alteration, stamping or manual schema repair is proposed.

Before execution, obtain explicit approval covering:

- A private custom-format backup and sanitized verification reports retained
  outside all repository/Git paths, for migration safety and recovery.
- Creation of **one uniquely named owned** `restropilot_seed_test_<unique_suffix>`
  database, restore into it, rehearsal of the existing migration, then deletion
  of only that database.
- A **conditional** development upgrade to the exact target only after restore,
  rehearsal, integrity and runner checks all pass and development still matches
  its approved baseline. If this third item is not approved, stop after rehearsal.

No production/shared database access, development restore/reset/drop, seed,
policy/service invocation, downgrade, data repair, AWS/Cognito or public writer
is included. A recovery restore into development requires separate authorization.

## Recorded state versus fresh preflight

The latest [execution verification](inventory-threshold-update-contract.md)
recorded development at `9eaf31c8d742`, with **24 application records** and
**17 application tables**, plus `alembic_version`. Retained synthetic evidence
contains one initial policy, command and successful event. The original balance
and domain rows were preserved. These are **historical observations**, not live
measurements made by this documentation task.

The [previous migration checkpoint](inventory-threshold-migration-verification.md)
preserved 15 older ID sequences and added two evidence-table sequences. The
recorded expected public sequence count is therefore **17**, not 15. This new
migration creates no table or sequence. Fresh discovery must verify the exact set.
Do not assume these counts establish current state or safe sequence values.

After approval, privately load existing local settings without printing a URL.
Verify the intended loopback development database, existing Docker PostgreSQL 16
service/volume and server identity. Cross-check application TCP and container
server identities; the clean worktree's name must not select a second Compose
project, database or volume. Reject routing overrides or unexpected targets.
Do not create/edit an environment file, expose credentials in command arguments,
change roles/permissions or start a replacement database to bypass a failure.

Confirm all of the following before creating the backup or temporary database:

1. Source has exactly the expected parent/target chain and one head; pin the
   installed Alembic version and migration/configuration source hashes.
2. Live development has exactly one parent revision `9eaf31c8d742`, the expected
   application/migration table sets and no unexplained schema drift. Compare
   against the parent schema, not the newer model fields absent at this parent.
3. Recorded rows/evidence still match the retained private checkpoint. If the
   private baseline is missing, do not manufacture agreement from counts alone;
   stop for a fresh, reviewed baseline decision.
4. No unexpected user schemas, extensions, views, functions, row/event triggers,
   invalid constraints or foreign-key violations are present. Existing two
   threshold UPDATE/DELETE immutability guards have the expected attachment/body.
5. Existing policy/command/event rows satisfy parent constraints and canonical
   intent/scope binding. Never infer relationships from names, emails or ML keys.
6. Operational tools are available and authorized. Missing tools, privileges,
   unhealthy PostgreSQL or target ambiguity cause a stop, not installation,
   permission changes or container recreation.
7. Application writers, administrative clients and background jobs are quiescent.
   Inspect remaining sessions; do not kill unknown clients automatically.

Stop and report any mismatch. Do not amend the baseline, delete evidence or
regenerate the migration merely to make a check pass.

## Baseline and private backup

Use read-only inspection to record privately:

- Every public table's count and deterministic hash of every original column/row,
  including timestamps, IDs, keys, fingerprints, prices and attribution.
- Public columns/types/nullability/defaults, primary/foreign/unique/check
  constraints, indexes and validation state; functions/triggers separately.
- All public sequences: definitions, increment/bounds/cache/cycle properties,
  qualified ownership and column-default bindings, `last_value` and `is_called`.
  Check consistency with maximum existing IDs **without** consuming values.
- Revision, PostgreSQL/database identity and relevant restore environment settings.

Keep raw data and backup contents private. Shared evidence may contain sanitized
counts, checksums and outcomes; never credentials, connection strings, tokens,
raw rows or personal identities. Use a private per-user directory outside Git
(mode `700`) and archive/reports mode `600`, with non-secret filenames.

Maintain writer quiescence throughout baseline, backup, rehearsal and development
verification. Compatible table locks can protect the baseline and backup from
row/DDL changes; release them before independently migrating the scratch target.
Table locks **do not block direct sequence calls**. Quiescence and exact sequence
state checks are additional requirements, not assumptions provided by the locks.

Create a custom-format backup, calculate its checksum, and verify archive listing
and readability. A readable listing alone does not prove restorability. Retain
this archive and private evidence after success; do not commit them.

## Owned restore and rehearsal gate

Record the fresh unique database name and ownership before creation; abort if it
already exists. Create from `template0`. Restore only into that database using a
single transaction, exit-on-error, no ownership/ACL restoration and no `--clean`.
This proves local schema/data recovery within those ownership/ACL exclusions,
not production identity/privilege recovery. Never restore over development.

Before migration, compare the restored baseline with development's original
backup baseline: all original rows/counts, schema semantics, functions/triggers
and sequence definitions/state/bindings. Across databases, identify objects by
qualified names and relationships rather than OID equality.

PostgreSQL previously rewrote eight CHECK-expression representations during
restore. Only the **exact previously reviewed table/constraint expression pairs**
from the retained private comparison register may be accepted in this
original-to-restored comparison. No generic cast/whitespace stripping, global
normalization or constraint suppression is allowed. Missing register, altered
literal/operator or any additional difference means stop for review. Once the
restore passes, use its **raw restored baseline** for scratch preservation checks.

Verify the restored target name and effective loopback peer before every phase.
A fresh subprocess running read-only `alembic current`, with a process-only
scratch `DATABASE_URL` supplied before settings import, must confirm that the
existing application-settings/Alembic wiring reaches the restored parent.
Do not reuse a process whose cached settings may point to development.

### Connection-bound migration execution

Current [env.py](../backend/alembic/env.py) always creates an engine and does not
consume `Config.attributes['connection']`. Ordinary CLI upgrade while another
connection holds exclusive baseline locks would wait on those locks; it does not
inherit that connection's gates or transaction.

For the gated rehearsal and development upgrade, qualify a private operational
runner using the installed Alembic's upgrade-step traversal and
`EnvironmentContext.configure(connection=...)` on an **already-begun pinned
connection**. Alembic must manage the version row through its normal migration
machinery. Assert that the selected step is exactly parent-to-target; use the
existing revision source unchanged. Do not call `script.run_env()`, stamp, run
`upgrade()` manually followed by version SQL, or modify application/Alembic files.
The step-construction interface is version-sensitive/private: pin and review it
against installed source and qualify the runner in the isolated restore before
allowing development execution. Stop if this cannot be demonstrated safely.

Acquire bounded locks in a deterministic reviewed order on the existing
application/version tables, recheck the target and raw baseline after acquiring
locks, run the migration, then run preservation/schema checks **on that same
connection before commit**. Confirm the outer transaction remains active;
no helper may silently commit. Use bounded connection/lock/statement timeouts;
contention is a stop, not an excuse to remove locks or kill clients.

Only commit the rehearsal after every check passes. Inspect it independently
through a fresh connection after commit. If target wiring, transaction ownership,
restore, schema, preservation or commit verification fails, stop before touching
development. Keep private diagnostic evidence and clean up only the explicitly
owned temporary database when safe; never delete an unknown database or force
termination to hide a cleanup failure.

## Exact expected additive changes and preservation

| Object | Allowed change; required preserved evidence |
| --- | --- |
| Existing policies | New non-null positive `revision`, default/baseline `1`. Preserve original ID, scope, ingredient, quantity and exact unit. |
| Existing initial commands | Add nullable expected-policy-ID/revision, both `NULL`; allow new update kind under the new kind/expected-state checks. Preserve all original fields, key, fingerprint and timestamp. |
| Existing events | Logical legacy `evidence_version=1`; new revision snapshots both `NULL`. Preserve every original field and timestamp; do not invent historical revisions. |
| Future successful events | Column default `evidence_version=2`; new null-safe outcome/snapshot constraints allow checked changed/unchanged revision evidence. Migration itself inserts no event. |
| Event INSERT guard | New enabled BEFORE INSERT trigger/function validating scoped parents, command kind/input and expected policy/revision; missing parents reject immediately. |
| Existing evidence guards | Both UPDATE/DELETE immutability guards remain enabled with unchanged behavior/attachments. |
| Tables and sequences | No new/dropped table or sequence. Same 17 application tables plus version metadata; exact sequence definitions/bindings/state retained. |
| Alembic metadata | Exactly one version row becomes `54e79c2ab610` through Alembic; no manual stamping. |

Compare every original column/row by projecting out **only** the added fields,
then check those added fields independently. No business quantity, actor, activity,
stock timestamp, order, price, recipe or audit-history mutation is permitted.
All per-table counts must match; migration metadata has its one intended change.

Verify type/default/nullability/constraint/index parity against current metadata,
including Numeric precision and foreign-key/uniqueness rules. Separately compare
actual function bodies and trigger attachment, event mask and enabled state:
metadata comparison alone cannot prove these procedural guards. Verify the exact
expected schema delta from the parent, not merely a table count or revision label.
Do not invoke a writer, insert probe rows, call `nextval`/`setval`, or run destructive
constraint tests in development or in the populated restored baseline.
The existing empty-scratch pytest fixtures must **not** target this restored DB;
they seed/clean data and are not backup-preservation checks.

## Conditional development upgrade and stop/recovery behavior

Only after approved rehearsal succeeds, independently verifies commit and deletes
its owned database with absence confirmed, may the approved development phase
begin. Reverify archive checksum, target identity, quiescence and exact original
baseline. If any data/sequence/schema/revision has changed, stop; do not silently
accept the newer state or reuse a stale backup.

Use the same qualified runner and connection-bound lock/baseline gate. Verify the
exact additive schema, original data and sequence preservation before commit,
then verify through a fresh connection after commit. Confirm independently that
`alembic current` resolves to `54e79c2ab610` on the intended development target.
Source has that head; no later migration is included by implication.

Before commit, failure means rollback and stop. If commit outcome is uncertain,
keep writers stopped and inspect revision/schema/data on a fresh connection;
**never automatically retry**, downgrade, stamp or restore over development.
Committed-but-unexpected state also means stop and report. The retained backup
supports a separately approved recovery decision, not automatic restoration.

Success preserves the 24-record checkpoint only if fresh preflight confirmed
that baseline; report actual before/after per-table counts and projection hashes.
Sequences may not be consumed to test behavior. An unexplained advanced sequence
is a failure even if application row counts match. No new threshold command or
matching retry is authorized by this migration plan.

## Completion evidence and next task

The future operation must report backup location privately, checksum/readability,
full restore result, runner qualification, exact migration/revision/table set,
legacy-policy/intent/event preservation, constraints/defaults/function/trigger
checks, before/after counts, sequence checks, cleanup and all warnings/anomalies.
Do not expose secrets or raw development rows. A source test/CI pass is not a
fresh operational result for the owner's database.

Fresh documentation source checks: **179 database-free tests passed**, with zero
failures/skips, covering update representations, initial compatibility, metadata,
offline migration and service boundaries. Database URL variables were unset.
Offline inspection confirmed one source head `54e79c2ab610`, its parent
`9eaf31c8d742` and 17 registered application tables. Source links and whitespace
checks passed. Astra reviewed the substantial safety plan and final document,
finding no remaining blockers. Its review was read-only; runtime qualification
and live database verification remain unperformed and require the approval above.

Prior PR #102's **449 targeted / 4,718 full tests** and successful PostgreSQL CI
are historical implementation evidence, not execution of this plan. No live
target, archive, restore, migration or sequence state was inspected or changed by
this document task.

**Single recommended next task:** review this plan and explicitly approve the
bounded backup, one owned restore/rehearsal and conditional local upgrade scopes.
Until then, no operational helper or database mutation is authorized by this plan.
Development schema readiness and overall Milestone #2A remain pending; deferred
frontend/agent acceptance, public authorization, real policy changes and later
milestones are not started or closed here.

## References

- [Existing additive migration](../backend/alembic/versions/54e79c2ab610_add_threshold_update_foundation.py).
- [Update execution contract](inventory-threshold-update-contract.md).
- [Persistence foundation verification](inventory-threshold-update-foundation.md).
- [Previous local migration verification](inventory-threshold-migration-verification.md).
- [Legacy/storage tests](../backend/tests/test_inventory_threshold_update_postgres.py).
- [Current metadata](../backend/app/models/inventory_threshold_configuration_event.py).
- [Initial evidence contract](inventory-threshold-configuration-contract.md).
