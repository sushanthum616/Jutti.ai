# Enterprise security baseline

Status DESIGNED controls with a repository gap assessment, November 18, 2026.
Existing protections are scoped below. This is not a certification, penetration
test or assertion that RestroPilot is production ready.

Use OWASP ASVS 5.0.0 as a versioned verification checklist, with a proposed Level 2
target for customer-facing workflows. Use OWASP Top 10:2025 as risk awareness
alongside that checklist. NIST SSDF 1.1 is the verified final development-process
reference; the 1.2 draft remains a separate watch item. Confirm standard versions
when implementation starts.
[ASVS](https://asvs.owasp.org/) ·
[Top 10:2025](https://top10.owasp.org/2025/) ·
[SSDF final](https://csrc.nist.gov/pubs/sp/800/218/final) ·
[SSDF publications](https://csrc.nist.gov/Projects/ssdf/publications)

## Threat and trust model

Assets include restaurant operational records, identity mappings, provider tokens,
documents, model/history artifacts, audit evidence and backups. Entry points
include the browser, all registered APIs, standalone agent ingress, local admin
commands, and future imports/webhooks/jobs/support tools.

The browser, model output and retrieved documents are untrusted for authorization.
Cognito proves external identity; PostgreSQL supplies current membership.
Operator authority and customer-data processing permission require a deliberate
trusted basis. Valid tokens, CORS and loopback binding each have different roles.

## Controls and gaps

| Surface | Current evidence | Required commercial control and acceptance |
| --- | --- | --- |
| Authentication | Strict access-token signature/issuer/client/time checks; scoped JWKS | Configured fail-closed startup, issuer/client ownership, expired/wrong-purpose tests and provider outage behavior |
| Authorization | /me plus owner/manager low-stock/history reads | Every exposed route/action must have explicit current DB eligibility; enumerate HTTP routes and startup profiles |
| Tenant isolation | restaurant predicates and selected composite FKs | Reject foreign resources at every read/write/join/job/export/cache/RAG boundary; two-org concurrent tests |
| Sessions | Browser PKCE/state handling, in-memory session and expiry cleanup | Review reload/refresh/logout/abandonment and XSS exposure; any cookie/BFF change requires a contract decision and CSRF controls |
| Secrets | Private local profiles, sanitized selected errors | Managed custody/rotation for hosted use, least privilege, no secret-bearing paths/logs/artifacts or browser POS keys |
| Input validation | Pydantic, strict business Decimal/unit rules | Bounds on payload, query cardinality, document size, dates and work admission; validation before expensive effects |
| Output/XSS | React UI and schema checks | Inspect markdown/HTML/link rendering, encode untrusted content and test stored/reflected injection; CSP proposal |
| CSRF | Explicit bearer headers on protected reads | Evaluate all browser write mechanisms; cookies require CSRF/session design and origin checks |
| Injection | Parameterized SQLAlchemy paths | Review raw SQL/import parsing; no model-generated executable SQL or shell commands |
| SSRF | Pinned Cognito endpoints, constrained fetcher | Fixed POS/model fetch destinations, no arbitrary URL tools, egress and DNS/redirect policy |
| Uploads | No commercial upload pipeline | Type/size/content checks, quarantine, malware path, storage isolation, signed access and tenant metadata before invoices/docs |
| Dependency security | Requirements and npm lockfile; CI tests | Transitive inventory, vulnerability scan, triage owner, notices and signed/pinned build references |
| Security headers | No centrally verified hosted baseline | HTTPS/HSTS, CSP, anti-framing and content-type policy tested on actual deployed origins |
| Rate/abuse controls | Agent concurrency cap and graph limit | Per-user/tenant admission plus infrastructure budgets; avoid unbounded queued model work |
| Brute force/recovery | Cognito direction | Verify provider recovery/MFA/throttle policy, invitation expiry and sensitive reauthentication in selected pool |
| Logs/telemetry | Module logs and selected sanitized messages | Redaction tests and bounded retention for request/user/provider/model fields; secret-bearing exception text suppressed |
| Audit events | Durable domain command/events | Restricted writer roles, support/admin audit, append/correct strategy and search permissions |
| Encryption | Provider HTTPS and local DB setup | Verify hosted transport, database/backups/object encryption and key/operator separation |
| Backups | Local verification history | Scheduled backups, isolated restore, retention, deletion handling and measured RPO/RTO |
| Invitations | Audited manual first-manager enrollment | Trusted invite target, single-use/expiry, role delegation bounds, audited acceptance and replay |
| Admin/support | UID-bound private local runner | Hosted operator identity, purpose-limited access, approval where risk warrants, privileged-action evidence |
| Exports | No commercial export boundary | Current membership, scoped immutable snapshot, expiring download, redaction and destination authorization |
| Deletion | No complete lifecycle | Tenant request authority, legal retention, erasure/tombstone handling, backup expiry and restore reapplication |
| Incident response | No demonstrated hosted process | Incident owner, revoke/contain/recover procedure, support communication and credential rotation drill |
| Payments | Square Sandbox preview only on branch | Keep raw card data outside RestroPilot; persist only necessary non-card operational references |
| AI documents/tools | Graph/evidence/local policy prototype | Authenticate ingress, request-local allowlist, tenant retrieval filters, prompt-injection tests, no token in model context |

Code anchors are [API assembly](../../backend/app/main.py),
[auth](../../backend/app/api/auth.py),
[low stock](../../backend/app/api/inventory_low_stock.py),
[history](../../backend/app/api/inventory_movement_history.py),
[token verifier](../../backend/app/core/cognito_token_verifier.py),
[agent API](../../agents/api.py) and [browser session](../../frontend/src/features/auth/session.ts).

## Release gates

The next read-pilot gate covers API launch safety, current membership, scoped reads
and concurrent/account-change failure cases. Before any customer data is hosted,
add verified readiness, secret custody, recovery and incident ownership. Before paid
writes, require privilege checks, duplicate-command/rollback/race evidence and
operator diagnosis on each supported workflow.

Map ASVS requirements to actual test cases and evidence as implementation proceeds.
Record exceptions with owner, mitigation, expiry and affected environment.
No SOC 2, PCI DSS, HIPAA or ISO certification has been established or claimed.

## Data/AI privacy

Do not train on customer data by default. Record processing purpose, provider
terms, residency needs, retention and a separately authorized training use where
applicable. Keep model weights, datasets, fonts, icons and code in distinct
provenance reviews. A generated answer and a citation can still expose foreign
tenant data unless retrieval and tool access enforce scope before generation.

## Revocation semantics to decide before rollout

Offline JWT signature/time checks cannot discover every Cognito logout or token
revocation before token expiry. The current protected routes also recheck local
User/link eligibility in PostgreSQL, so local deactivation can deny later requests
within the documented request snapshot. Decide the access-token lifetime,
provider/local revocation coordination, browser cleanup, cache invalidation and
long-running request/job windows before a hosted rollout. Do not promise immediate
global revocation from local verification alone.
[AWS revocation behavior](https://docs.aws.amazon.com/cognito/latest/developerguide/token-revocation.html)
