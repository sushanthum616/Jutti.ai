# Enterprise database assessment

Scope is models and Alembic source on main 29346fb. No database introspection,
query execution plan, customer records or sequence state was inspected.

## Existing assets and gaps

| Concern | Evidence | Assessment and next action |
| --- | --- | --- |
| Revision chain | backend/alembic/versions, current head 54e79c2ab610 | Seven revision files, CI upgrades an empty scratch DB and checks metadata. Add rehearsals from retained earlier releases for hosted upgrades. |
| Tenant ownership | restaurant_id on operational tables | Application location scope exists, no organization model or universal row policy. |
| Relationship integrity | composite FKs in inventory movements, operations, thresholds/events | Reuse these patterns. Orders/items/recipes and older snapshot relations still require full cross-location audit. |
| Exact values | Numeric quantities/costs and positive/nonnegative checks | Preserve decimal strings and supported ranges. Currency and unit conversion need explicit source rules. |
| Command replay | inventory_operation, threshold command/event and identity event uniqueness | Strong per-domain foundation. Avoid a replacement generic event framework that changes retry outcomes. |
| Actor and action audit | cancellation, movements, threshold history and identity events | Durable evidence exists by domain. No universal immutability or privileged-DB tamper resistance is established. |
| Concurrency | service-owned transactions, deterministic locks, conditional lifecycle versions | Tests cover important retries/rollback/races. Broader workloads and lock contention are unmeasured. |
| Indexes | domain uniqueness and movement-history indexes | Presence of indexes does not prove acceptable reporting plans. Collect EXPLAIN ANALYZE on authorized representative scratch workloads. |
| Time | timezone-aware timestamps and restaurant-local report dates | POS business-day rules must be mapped explicitly, including daylight-saving changes. |
| Pagination | movement-history cursor selects a page after complete snapshot validation | Many lists are unbounded and history still processes the full ledger. Measure growth before a SQL-level bounded-query redesign that preserves reconciliation. |
| Deletion | mixture of older deletion routes and protected evidence FKs | Prefer deactivate/archive for referenced operational resources. Preserve audit and legal retention decisions. |
| Backups | local backup/restore evidence in prior work | No scheduled protected hosted backup, PITR or measured RPO/RTO is established. |
| Retention/high volume | no partition/retention lifecycle | Measure growth before partitioning. Separate reporting/export load if evidence warrants it. |

[Models](../../backend/app/models) · [Migrations](../../backend/alembic/versions) ·
[CI migration gate](../../.github/workflows/backend.yml) ·
[History repository](../../backend/app/repositories/inventory_reconciliation.py)

## Safe migration proposal

1. Inventory legacy data anomalies using read-only, explicitly approved queries
   on a private snapshot. Report collisions and mixed-restaurant relationships.
2. Resolve ownership with the data owner. Preserve records and original evidence.
3. Add supporting keys/indexes and constraints using a reviewed additive plan.
   PostgreSQL concurrent index operations have transaction restrictions that
   require an explicit Alembic strategy.
4. Rehearse against an isolated restore at every supported starting revision.
   Compare record checksums/counts, constraints, sequences and application behavior.
5. Document lock/runtime budget, deployment compatibility, rollback limitations
   and forward recovery. Approve the migration independently of this report.
6. Verify readiness and post-deploy application checks, then retain restore proof.

[PostgreSQL concurrent indexes](https://www.postgresql.org/docs/16/sql-createindex.html) ·
[Alembic operations](https://alembic.sqlalchemy.org/en/latest/ops.html)

## Audit evolution

Retain current domain events as the authoritative business evidence. Evaluate a
common searchable projection with actor, organization/location, resource, action,
old/new facts where applicable, command/request reference, source, result and time.
Treat access logs, denied attempts, business evidence and support actions as
different retention/security classes.

Corrections should append a reversal or explicit corrective event. Audit references
cannot themselves prove operator authority. Protect event tables with restricted
DB roles and privileged-operation monitoring. Evaluate exports or stronger
tamper evidence only for a documented customer requirement. Database audit logging
can supplement domain evidence but does not replace it.
[Identity evidence](../../backend/app/models/user_identity_event.py) ·
[pgAudit](https://github.com/pgaudit/pgaudit)

## Backups and privacy

Choose encrypted backup storage, separate restore authority and retention before
paid data. Restore to an isolated environment and test both relational and
application invariants. A deletion request needs a policy for live data, retained
financial/audit records, replicas, exports and backup expiry. Restoring a backup
must reapply authorized deletion tombstones before customer access.
[PostgreSQL continuous archiving](https://www.postgresql.org/docs/16/continuous-archiving.html)

Partitioning, read replicas and a warehouse remain P3 evaluation options. The
current workload has no measured bottleneck that justifies them.
