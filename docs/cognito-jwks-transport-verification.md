# Cognito JWKS transport feasibility verification

**Historical experiment result:** the approved localhost experiment is complete.
Standard synchronous HTTPX phase timeouts did **not** establish the then-required
hard whole-fetch deadline.
No production adapter, configuration or deadline-policy change is approved by
these passing tests. The owner later approved a narrower cooperative MVP policy;
see the [dated policy addendum](#6-subsequent-policy-approval--october-17-2026).

- **Milestone:** #2A — Inventory Intelligence; project stage Week 5.
- **Task:** localhost-only HTTPS feasibility, explicitly approved October 17, 2026.
- **Branch/base:** `test/cognito-jwks-transport`, main `bd62a65` after PR #117.
- **Scope:** tests and this handoff only; preserve existing demo data and original
  backup checkout. No AWS/external requests, PostgreSQL, runtime dependencies,
  application configuration or HTTP/authentication wiring.

## 1. Environment and test boundary

Existing WSL Ubuntu 24.04 environment: Python 3.12.3, HTTPX 0.28.1,
httpcore 1.0.9, cryptography 50.0.2, OpenSSL 3.0.13. No packages were installed.
HTTPX remains a development dependency; it was not promoted to runtime.

The [test module](../backend/tests/test_cognito_jwks_transport_feasibility.py)
contains 17 cases. Its experimental client/stream helper is local test machinery,
**not a reusable application transport or accepted Cognito adapter**. It has no
absolute-deadline enforcement. The existing provider/verifier remain unchanged.

Fixtures bind only IPv4 `127.0.0.1` on OS-assigned ports. Socket `connect`,
`connect_ex`, connection creation and resolution are guarded to reject peers
outside the fixture-owned ports. The resolver returns literal loopback addresses;
no public DNS is queried. A guard self-test rejects unowned/nonloopback peers
before connecting. SQLAlchemy Engine connections are prohibited in this module.

TLS uses an ephemeral generated test CA and leaf certificates with an IP SAN.
Verification is enabled throughout; the valid client explicitly trusts the test
CA. The wrong-host case connects to the same permitted IP using a mismatched
certificate SAN. Private certificate/key files are created outside Git, removed
at fixture teardown and their removal asserted. No private material is printed.

Each experimental fetch has a fresh HTTPX client with explicit TLS context,
`trust_env=False`, `follow_redirects=False`, transport `retries=0` and finite
connect/read/write/pool phase waits. Requests ask for identity encoding; the helper
rejects unsupported encoding/status and counts raw body bytes during streaming.
These rejection policies belong to the test helper, not automatic HTTPX guarantees.

## 2. Observed localhost evidence

| Case | Actual evidence and its limit |
| --- | --- |
| Trusted local TLS | Generated-CA/IP-SAN verified handshake and a bounded streamed body succeeded. This is not AWS certificate acceptance. |
| Untrusted CA / wrong IP SAN | Both calls raised HTTPX `ConnectError`; observation at the actual SSL boundary confirmed `SSLCertVerificationError`, including IP mismatch for the wrong-SAN case. Verification was never disabled. |
| Redirect / status | 302 and 503 were rejected. Server observed only `/keys`; the relative redirect target was not requested. |
| Encoding / body bounds | Unsupported gzip metadata, excessive declared size and excessive chunked body were rejected by the helper. Truncation raised a protocol error. No decompression or body truncation was used as a workaround. |
| Header stall | A 0.25-second read timeout raised `ReadTimeout` after approximately 0.254 seconds. |
| Body stall | A 0.25-second read timeout raised `ReadTimeout` after approximately 0.297 seconds. |
| TLS handshake stall | A 0.25-second connect phase timeout raised `ConnectTimeout` after approximately 0.254 seconds. TCP-connect stalls and external TLS intermediaries were not tested. |
| Continuous trickle | Twenty bytes arrived about 0.1 seconds apart under a **0.750-second read timeout** (also the connect timeout). The response completed in approximately **2.013 seconds**, exceeding both that read timeout and the separate **1.000-second illustrative total budget** without a phase timeout. The total budget is greater than either phase timeout, matching the provider relationship. |
| Simulated resolver delay | A synchronous, guarded resolver stub delayed 0.6 seconds then returned loopback. The call succeeded in approximately **0.604 seconds**, exceeding its **0.200-second connect timeout**. This is a controlled stub result, not a measurement of real DNS. |
| Ambient state / cookies | Deliberately unusable proxy/CA environment settings did not override explicit configuration. Two fresh-client requests sent identity encoding and neither Authorization nor a response's prior cookie. This does not prove every possible credential injection path. |
| Cleanup | Opened response objects and clients were closed on exercised success/rejection/error paths. Listener/handler threads were stopped and joined, including shutdown without a request. Unexpected server exceptions fail teardown. These checks are not an exhaustive OS-level leak proof. |

Elapsed values are observations from the final targeted run, not performance
promises or precise upper bounds. Test timing values are synthetic and do not
approve the candidate deployment limits in the design. Every handler, event wait,
socket phase and join has finite fixture bounds. No future timeout is presented
as cancellation of a running operation.

## 3. Verification results

Primary-session verification on October 17, 2026:

- **421 targeted tests passed**, zero failures/skips: 17 new transport cases plus
  the existing provider, verifier and current-user schema/service selection.
- **3,868 tests passed across 72 files**, zero failures/skips, in the broader
  database-free backend selection plus the approved localhost experiment.
- Two existing dependency warnings: Starlette/httpx test-client deprecation and
  anyio portal-alias deprecation. No dependency changes were made to suppress them.
- **34 database-backed test files were excluded**. The full PostgreSQL backend
  suite was not rerun, and the development database was not accessed.
- Source hashes confirmed unchanged provider, verifier, application/configuration,
  current-user service and dependency files. No frontend, ML or agent changes.

The first experiment run exposed two test assertions that assumed HTTPX retained
typed TLS errors in its cause chain. The assertions were corrected to observe
the actual SSL verification boundary. Both rejection cases then passed, followed
by the complete targeted and broader runs. TLS validation was preserved.
Astra then required a stronger trickle case that outlives both the read timeout
and a compatible total budget; the final results above use that corrected case.
Certificate cleanup was also extended to cover setup failures.

Historical 404/3,851 totals belong to the earlier offline-provider task; they are
not the current transport result. Earlier PR #115/#117 CI checks cover those
commits, not this new experiment. Fresh GitHub CI for this branch is not claimed
by local results. Private raw logs/JUnit/timing observations stay outside Git.

## 4. Interpretation and remaining acceptance gates

At the time of the experiment, the [provider design](cognito-key-provider-design.md#9-deployment-and-transport-review-proposal--not-approved)
required a hard bound on total fetch duration. The existing provider rejects late
results only after its injected callback returns; it cannot stop a hung callback.
The two counterexamples demonstrate why ordinary phase timeouts alone are
insufficient evidence for that requirement. The standard synchronous HTTPX
candidate is **not accepted for the hard-total-deadline contract** by this report.

The experiment itself did not authorize a contract change. Do not convert a
caller/future wait timeout into a claim that sockets, DNS work or worker resources
stopped. No custom networking,
process isolation, background worker or hidden retry subsystem was introduced.

Unverified: real DNS cancellation, external TLS/proxy/CA behavior, absolute
whole-operation interruption, real Cognito issuer/rotation, deployment-wide
resource/rate limits, live identity admission and public endpoint authorization.
Actual issuer/client, audience/scopes/leeway, numeric deployment limits and runtime
HTTP-client selection remain separately reviewable. No real user is provisioned
or activated. Public-write rollout remains blocked by its existing auth gates.

## 5. Handoff

- Safe to rely on: the tested local phase-timeout, validation and cleanup behavior,
  with the explicit fixture and version limits above. Existing offline provider
  and identity tests still pass.
- Not safe to claim: accepted live transport, a strict five-second production
  deadline, working Cognito login, `/me`, public write authorization, or milestone
  completion.
- **Historical next task:** review the whole-fetch deadline requirement before
  authorizing an adapter. The subsequent policy decision is recorded in section 6;
  the next task is to prepare a bounded adapter plan for separate approval.
- Milestone #2A remains open. Trusted internal inventory work and the existing
  synthetic demo continue independently; Swagat's historical contract review and
  the data-work hold remain unchanged.

Astra final review: the trickle evidence correction was accepted; no remaining
blockers. The architect reviewed source and primary-run evidence, not an independent
test run. Final local links, task scope and whitespace checks passed before commit.

## 6. Subsequent policy approval — October 17, 2026

After the experiment, the owner explicitly approved the [MVP cooperative timeout
policy](cognito-key-provider-design.md#94-approved-mvp-cooperative-timeout-policy):
five seconds is a result-acceptance budget, not a hard DNS/OS or callback
cancellation guarantee. This changes the former requirement; it does not change
the measurements or turn their counterexamples into stronger transport evidence.

Finite phase waits, streamed-body/admission bounds, strict key validation,
late-result rejection and no expired-key fallback remain required. A blocked
callback retains its leader slot; no automatic provider-instance replacement is
allowed while that work remains blocked. Recovery needs completion or a controlled
process restart, with no restart authorized by the policy decision itself.

Only the policy and five-second duration are approved. The other eleven deployment
limits, adapter/library selection, runtime dependency promotion, actual provider
configuration, live requests, AWS/database changes, provisioning and HTTP rollout
remain separately gated. No runtime code, tests or dependencies changed and no new
experiment was run to record this approval. The next task is a bounded offline
adapter implementation plan for separate approval.
