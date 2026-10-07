# Inventory threshold command/audit migration verification

Verified: **October 7, 2026**.
Owner: Backend / Database.
Milestone: **#2A — Inventory Intelligence**; project stage: **Week 5**.
Week labels describe the project plan, not the calendar.
Application source checkpoint: `ab7331d` (after the execution-contract PR merged).

## 1. Result and scope

**Passed:** the existing local PostgreSQL 16 development database was upgraded
from `66026180a7bf` to `9eaf31c8d742` after a successful private backup,
isolated restore and migration rehearsal. Independent `alembic current` output
was `9eaf31c8d742 (head)`.

The database now has **17 application tables**, plus the separate
`alembic_version` metadata table. All **21 pre-existing application records**
retain their original counts and row fingerprints. All **15 pre-existing
sequences** retain their definitions, ownership, default bindings and states.
The two new evidence tables are empty and their sequences remain uncalled.

This completes the local schema-readiness checkpoint. It does not configure
threshold values, prove a new live writer invocation, enable public writes,
implement authentication or complete the overall team inventory milestone.
This document records an authorized operation; it is not authorization to repeat
migrations, restore data or configure business policy in another environment.

## 2. Migration reviewed

Existing migration:
[9eaf31c8d742_add_threshold_command_audit.py](../backend/alembic/versions/9eaf31c8d742_add_threshold_command_audit.py).
Parent: `66026180a7bf`. No migration was generated, edited or stamped.

The additive changes are:

- Supporting `uq_inventory_thresholds_scope_id` on
  `inventory_thresholds(restaurant_id, ingredient_id, id)`; the existing
  restaurant/ingredient unique constraint remains present.
- `inventory_threshold_commands`: durable restaurant-scoped command/key binding,
  actor reference, requested ingredient snapshot, fingerprint/version/kind,
  exact quantity/unit and registration timestamp.
- `inventory_threshold_configuration_events`: one successful event per command,
  scoped actor/ingredient/policy references, previous/new snapshots, outcome and
  configuration timestamp.
- One `public.reject_threshold_evidence_mutation()` function and two enabled
  BEFORE UPDATE OR DELETE row triggers attached to the evidence tables.

There is no business-row DML, backfill, seeding, stock activation or automatic
threshold choice. The registry's requested ingredient ID remains an input
snapshot, deliberately without an ingredient FK; successful evidence has the
scoped parent references defined by the approved contract.

## 3. Target and safety gates

The existing repository PostgreSQL service was healthy. Application TCP and
container tools were checked against the same PostgreSQL server identity.
The existing container was pinned rather than assuming that this clean worktree's
directory name selected the original Compose project or volume.

Preflight confirmed the intended loopback development target, PostgreSQL 16,
normal replication behavior, the expected public schema, exactly one parent
revision, 15 application tables and zero parent metadata differences. No other
development client connections or running application server processes were
observed. No unexpected user schemas, views, functions, event triggers or ordinary
row triggers were found at the parent checkpoint.

Application settings were loaded privately from the existing local configuration;
no configuration file was created or edited. Environment URL overrides and URL
routing options were rejected. The configured localhost resolved to loopback;
operational connections were pinned to the verified IPv4 loopback target.
Connection, statement and lock timeouts bounded verification and migration work.

SHARE locks protected the original application tables and version table during
backup and rehearsal. Before each migration, an ACCESS EXCLUSIVE lock gate
rechecked the expected snapshot. Development used the **raw original baseline**;
the scratch migration used the **raw restored baseline**. Target preservation and
schema checks ran before commit and again after commit.

Table locks do not prohibit direct sequence calls. Writer/client quiescence and
exact sequence-state comparisons were additional checks; no development
`nextval`, test insert or synthetic writer invocation was used.

## 4. Private backup and isolated restore

A new custom-format archive was retained outside the Git repository in a private
per-user backup directory. The containing directory was checked as mode `700`;
the archive and private reports were mode `600`. The archive checksum matched,
archive listing succeeded, and a full isolated restore was verified.

The exact local archive path, checksum, operational helper and verification JSON
remain in the owner's private evidence. No archive, credentials, database row
contents or machine-specific backup paths are included in this commit.

One uniquely named, owned `restropilot_seed_test_threshold_upgrade_*` database
was created from `template0`. Restore used a single transaction, exit-on-error,
no ownership restoration and no privilege restoration. It did not use `--clean`
or restore over development. The restored original rows, sequence states,
column definitions, constraints, indexes and database environment were compared.
This proves local schema/data recoverability, not production role/ACL recovery.

### Reviewed CHECK-expression representation difference

An earlier strict comparison stopped before any migration because PostgreSQL
redistributed text casts from an ARRAY constructor onto its individual literals
in eight existing CHECK expressions. All original row hashes and sequence states
already matched; the earlier owned temporary database was deleted and development
remained at its parent revision.

Astra reviewed all eight full expression pairs. Only those exact pairs, keyed by
table and constraint, were accepted during the subsequent original-to-restored
comparison. Every other snapshot field remained exact. There was no global cast
stripping, broad schema normalization or database constraint repair. Changed
literals, operators, missing/invalidated constraints and unrelated row/sequence
changes were rejected by focused verifier checks.

After that correction, the fresh restore and migration rehearsal passed. The
successful rehearsal database was deleted, and its absence was confirmed before
the development upgrade. No temporary database from either attempt remained.

## 5. Before/after records

Counts refer to the verified local development database, not other teammates'
databases. Each existing table's complete row fingerprint also matched.

| Application table | Before | After |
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
| inventory_thresholds | 0 | 0 |
| inventory_threshold_commands | absent | 0 |
| inventory_threshold_configuration_events | absent | 0 |
| **Total application records** | **21** | **21** |

`alembic_version` retained one row, changing only from the parent revision to
`9eaf31c8d742`. It is not an application entity.

## 6. Schema, integrity and sequence verification

Rehearsal and development checks confirmed:

- Exact expected table set and zero Alembic metadata differences, comparing
  column types and server defaults. Existing schema remained unchanged apart
  from the intended supporting threshold unique constraint and its index.
- Primary keys, scoped foreign keys with restrictive deletion, command/key and
  event/command uniqueness, and validated CHECK constraints.
- Exact `Numeric(12, 4)` quantity precision, required/null fields, bounded strings,
  UUID key storage and `now()` defaults. Both new timestamps were independently
  confirmed as `timestamp with time zone` in the live catalog.
- Two ordinary enabled row triggers with the correct table/function attachment,
  BEFORE UPDATE/DELETE event mask, and expected function body/error code `55000`.
- Original sequence definitions, ownership, ID defaults, `last_value` and
  `is_called` preserved. All were checked against existing maximum IDs without
  consuming a value. Both new integer sequences had valid ownership/default links
  and initial state `last_value=1`, `is_called=false`.
- No unexpected schema delta, business-data loss or additional threshold/audit rows.

Immutability protects ordinary UPDATE/DELETE; privileged changes and TRUNCATE
remain outside that guarantee. Schema comparison alone is not a new enforcement,
concurrency or service-invocation test.

## 7. Verification evidence and test-count boundaries

The operational checkpoint passed backup/readability/checksum, restore,
migration rehearsal, ownership-scoped cleanup, development migration,
precommit/postcommit preservation checks and independent Alembic/type checks.
Astra reviewed the correction and final evidence, finding no completion blockers.
The primary agent checked live state; Astra's final review used saved evidence.

Supporting checks from this migration work:

- **103 database-free backend tests passed** during preflight, before the first
  stopped rehearsal. These covered schemas, service validation, metadata and
  offline migration definitions.
- **38 focused verifier assertions passed** for the corrected comparison;
  Astra independently passed **46 comparison assertions**. These are operational
  verifier checks, not additions to the backend pytest count.

The earlier implementation results remain historical: **269 targeted tests**,
**4,114 full backend tests**, and **3 focused assertion rechecks** passed, with
merged PostgreSQL CI confirming the full suite without skips. See the
[execution contract](inventory-threshold-configuration-contract.md#9-verification-evidence-and-reproducibility-boundary).
No fresh full backend suite or writer tests were run against development during
this checkpoint. No test-count increase or overall milestone completion is implied.

## 8. Handoff and remaining work

The verified local schema now satisfies the internal initial-configuration
service's migration prerequisite. The existing trusted actor, locking, exact-unit,
create-only and idempotency rules remain unchanged. No threshold values or actor
invocations were approved or executed by the migration operation.

Public write rollout remains blocked until authentication and authorization are
implemented, tested and approved. Amazon Cognito remains the approved provider;
PostgreSQL remains authoritative for roles, restaurant membership and authorization.
Active-policy update/delete, frontend controls and agent write tools remain
separate scope. No authentication, AWS or teammate implementation changed here.

**Single recommended next backend task:** agree an explicitly synthetic local
initial-threshold configuration plan, including ingredient IDs, exact units,
quantities and eligible trusted actor, before executing any configuration command.
Do not infer PostgreSQL IDs or operational thresholds from ML source keys or
unapproved forecasting assumptions.

## References

- [Execution contract](inventory-threshold-configuration-contract.md).
- [Approved configuration design](inventory-threshold-configuration-design.md).
- [Migration source](../backend/alembic/versions/9eaf31c8d742_add_threshold_command_audit.py).
- [Migration/model checks](../backend/tests/test_inventory_threshold_configuration_migration.py).
- [Existing isolated PostgreSQL tests](../backend/tests/test_inventory_threshold_configuration_postgres.py).
- [Database operations](database-operations.md): initial-schema/seed examples are
  historical; do not run them as this upgrade procedure.
