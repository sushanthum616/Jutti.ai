# Operations, reliability and delivery assessment

Status DESIGNED operational targets. Repository evidence covers local tools and
CI; no production account, deployed resource, hosted log system or customer
dataset was inspected.

## Current maturity

| Area | Evidence | Commercial gap |
| --- | --- | --- |
| Environments | Loopback PostgreSQL Compose, private dev profiles, guarded CI scratch database | Defined staging/production accounts, secrets and datasets |
| Build/CI | Backend/PostgreSQL, frontend, agent and ML workflows | Immutable deploy artifact, promotion, release approval, rollback and smoke tests |
| Readiness | /health returns status ok | Dependency readiness and degraded-mode policy; liveness must remain distinct |
| Telemetry | Module logs; agent run IDs and timing | Shared request correlation, safe metrics/traces, retention, alerts and incident workflow |
| Backup/recovery | Prior isolated local backup/restore checks | Scheduled encrypted backup/PITR and recovery drill with measured timing |
| Background processing | No durable general worker | Tenant-scoped jobs, retry/backoff/idempotency, status and dead-letter recovery |
| Performance | Functional concurrency tests | Representative load, saturation, pool/lock/query and AI/provider budget evidence |
| Support | Local operator workflow and handoff docs | Customer diagnostics, access boundaries, escalation ownership and service hours |

[Compose](../../docker-compose.yml) · [CI](../../.github/workflows) ·
[API health](../../backend/app/main.py) · [Agent limits](../../agents/api.py)

## Proposed minimum observability

Start with redacted structured logs and server-generated correlation IDs for
approved API reads. Record route template, safe tenant/location identifier,
outcome, latency and dependency category. Keep labels bounded. Tokens, credential
headers, complete model prompts, private documents and raw customer/payment
payloads stay out of logs.

Measure request/error rate, latency distributions, auth/provider failures,
database pool wait, query/lock time and readiness. When jobs/connectors are
introduced, add backlog age, last-success watermark, retries, dead-letter count
and reconciliation differences. For ML track generation, eligible coverage,
freshness and observed error when actuals arrive. For agents track authorized
tool outcomes, grounded-answer evaluation, latency and cost.

Evaluate a small OpenTelemetry instrumentation/export path, with redaction and
sampling before a hosted service. An SDK alone does not supply useful dashboards,
storage or an incident process.
[OpenTelemetry concepts](https://opentelemetry.io/docs/concepts/observability-primer/)

## Candidate beta targets

These are planning targets for approval and measurement, not achieved SLOs or
customer SLAs. Define service windows, workload and excluded caller failures
before accepting them.

| Signal | Candidate internal beta target | Measurement and dependency |
| --- | --- | --- |
| Core read availability | 99.5% successful eligible requests over 30 days | Backend 5xx/timeouts in hosted pilot; separate provider failure attribution |
| Core DB read latency | p95 below 1 second for agreed representative pilot workload | At least two tenants, representative history and bounded concurrency; baseline before commitment |
| Page usability | Main action usable within 3 seconds at p75 on agreed device/network | Real user or controlled trace plus API dependency timing |
| Authentication | Track provider and app failures separately; investigate baseline first | No invented authentication-success target without user/error denominator |
| Durable jobs | 99% of eligible jobs within agreed task-specific deadline | Deadline and retry budget defined per sync/report job |
| Recovery | RPO at most 1 hour, RTO at most 4 hours as initial feasibility target | Requires selected backup/PITR architecture, costs and successful timed restore |

If hosting/cost cannot support these values, revise transparently before selling.
Agree support availability and incident response separately from uptime.

## Delivery and recovery

Use one modular API deployment and the current separate model runtime where
needed. Evaluate managed PostgreSQL plus a small AWS container hosting path
through a reviewed architecture/cost decision. Prefer one infrastructure-as-code
tool after selection. Copilot CLI is archived and past its documented end of
support, so reject it for new deployment.
[Copilot source/EOL](https://github.com/aws/copilot-cli)

Promote the same immutable build through staging and production. Plan DB upgrades
with compatibility, lock/time limits, backup and forward recovery. Rolling back
an app does not automatically reverse a data migration. Capture actual smoke
checks on deployed HTTPS/Cognito/CORS, and exercise failure/recovery on staging.

Assign an incident lead and backup owner, a customer communication owner and a
credential-rotation path. Retain a tested known-good release and maintenance
procedure. After restore, verify memberships, audit chain, sequences, data
checksums and tenant-deletion records before re-enabling traffic.

## Job design gate

When sync/forecast/report work outgrows a bounded request, compare a simple
PostgreSQL-backed worker design with a managed queue. Do not introduce multiple
brokers. Every job needs tenant/location, source generation, idempotency identity,
state, attempt/time budget, cancellation/expiry, error category and safe replay.
Apply backpressure and fairness so one location cannot exhaust the worker fleet.
[AWS backlog guidance](https://aws.amazon.com/builders-library/avoiding-insurmountable-queue-backlogs/)

## Performance plan

Define representative restaurant counts, records/history, read/write mix,
concurrency and provider behavior before testing. Measure tail latency, pool
exhaustion, locks, CPU/memory and failure recovery on isolated workloads. Add
pagination and query/index improvements from measured plans. Cache only with
tenant/permission/date/generation-aware keys. Partitioning, replicas and new
services require demonstrated need.

No scale, availability, cost-per-location or recovery guarantee is established by
the current functional tests.

## Data-purpose and privacy inventory proposal

| Data class | Purpose | Access and retention decision |
| --- | --- | --- |
| Identity/profile and membership | Login and location permissions | Cognito/application operators by role; recovery and deletion procedure required |
| Orders, stock, recipes, expenses and business audit | Restaurant operations and traceability | Current location permissions; customer/legal retention to agree before hosting |
| POS credentials and integration references | Authorized read/synchronization | Backend secret custody; token rotation/revocation on disconnect |
| Forecast history/features/artifacts | Approved prediction and evaluation | Source/purpose-bound access; separate explicit permission for training |
| Questions, retrieved passages and tool traces | Deliver and diagnose supported answers | Minimum collection, redaction, chosen AI provider terms and bounded retention |
| Reports/exports and backups | Customer reporting and recovery | Scoped expiring access; retention/deletion reconciliation including restored backups |

Agree ownership, processing purpose, region/residency, retention periods, export
rights and deletion exceptions with the pilot customer. Export requests must
recheck current authority. Do not interpret a logged question or available dataset
as permission for future training.
