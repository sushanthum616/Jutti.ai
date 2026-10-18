# Cognito JWKS fetcher: controlled transport verification plan

Status: **Proposed for owner review. Execution is not authorized by this document or its merge.**
Prepared October 18, 2026, against main `0eabcc4` after PR #121.
Owner: Sushant Humagain — Backend / Database.
Milestone: **#2A — Inventory Intelligence**, project stage **Week 5**.
Branch: `docs/cognito-fetcher-verification-plan`.

## 1. Purpose and current evidence

Verify the existing synchronous `HttpxJwksFetcher` through real HTTPX, HTTP parsing
and TLS sockets in a strictly owned local fixture. Do not redesign the provider,
change authentication policy or integrate authentication into the application.

[PR #121](https://github.com/sushanthum616/RestroPilot/pull/121) merged commit
`7f95261`; all four PR CI jobs passed: PostgreSQL backend, frontend, ML and agents.
Its primary local evidence is **479 targeted** and **3,926 broader database-free**
tests passed, zero failures/errors/skips; two existing warnings in the broader
selection. Totals overlap. These counts describe the merged offline implementation,
not a new test run for this plan or a count extracted from CI.

The [75 fetcher tests](../backend/tests/test_cognito_jwks_http.py) use injected
responses and mock transports. They establish request/limit validation, fixed
transport options, response bounds, cooperative deadline checks, cleanup paths
and synthetic signed-token integration. They do not establish real TLS, protocol
parser behavior or socket timing/cleanup for the adapter.

The [historical 17-case experiment](cognito-jwks-transport-verification.md) used a
separate phase-timeout client and fetch helper. Its observations remain valid for
that experiment; passing it does not verify the merged adapter. Preserve that
module/report and their historical counts without relabeling them as new evidence.

## 2. Proposed smallest implementation scope

Subject to separate explicit owner approval:

1. Add `backend/tests/test_cognito_jwks_http_transport.py`: controlled local TLS
   cases that invoke the actual [fetcher](../backend/app/core/cognito_jwks_http.py).
2. Add `docs/cognito-fetcher-transport-verification.md`: observed results, versions,
   exact commands/selections, timings, cleanup evidence and remaining limitations.

No production module, dependency, runtime setting, model, migration or route change
is planned. Reuse the existing finite `LocalServer` harness where practical without
calling its experimental fetch helper or importing test code into production.
Avoid accidentally activating its old autouse fixtures alongside the new routing
guards; check fixture ownership and teardown order explicitly.
Small test-only fixture adaptations may be local to the new test module. If safe
reuse needs another file or a real adapter defect is found, stop and report the
concrete issue before expanding the approved implementation scope.

## 3. Isolation and trust boundary

- Bind fixture listeners only to IPv4 `127.0.0.1` on OS-assigned ports. Register
  each owned port and retain registration until all owned listener/handler threads
  have stopped and joined. Close sockets during teardown; unregister only afterward.
  No LAN/public listener, development server, database or external endpoint.
- Construct an ordinary supported synthetic issuer profile. Keep its derived
  HTTPS URL, configured hostname, port 443 and JWKS path unchanged in the request
  presented to the fetcher. No arbitrary runtime URL or public client/factory
  parameter is added; no production issuer configuration is selected.
- Use **test-only connection routing**, not ordinary DNS behavior: override
  resolution in this test process only to accept the exact configured
  hostname and port, return one owned loopback socket address, and never delegate
  to public/system DNS. Guard real `connect`, `connect_ex`, connection creation
  and resolution paths; reject every non-owned peer before connection. Block
  SQLAlchemy Engine connection paths. Self-test those guards. Keep both resolution
  and socket guards installed until all fixture threads have terminated, then
  restore the original functions.
- The resolver mapping changes only the destination socket address. Preserve
  the configured hostname in Host and TLS SNI. Inspect both at the fixture so a
  test cannot silently become a hostname-free or URL-rewritten shortcut.
- Generate an ephemeral test CA and server certificates with a matching hostname
  SAN, plus controlled wrong-SAN/untrusted variants. Keep CA private material in
  memory; temporary leaf private-key files, when required by SSL, must have private
  permissions outside Git and be deleted even on fixture setup failure. Do not
  print or retain private keys, tokens, connection secrets or raw credentials.
- Monkeypatch only the existing private `_build_transport` seam to create a real
  HTTPX transport with the explicit generated-CA SSL context. Certificate and
  hostname verification stay enabled; `trust_env=False`, `retries=0`, `proxy=None`.
  Keep application code and machine CA/proxy/security configuration unchanged.
- This test trust substitution proves local CA/name enforcement through the real
  stack. It does not prove AWS/public-root trust, actual Cognito connectivity or
  the production trust store. Existing offline tests separately check the fixed
  production factory options. No `verify=False` or global trust-store change.
- Use synthetic JWKS and newly generated in-memory signing keys only. No real
  users, local datasets, accounts, identity activation or PostgreSQL fixtures.

## 4. Required cases and observable outcomes

| Case | Required evidence; limit of the claim |
| --- | --- |
| Valid trusted TLS and bounded JWKS | Exact method, path, Host and SNI observed; actual fetcher returns bounded raw bytes. One synthetic provider/verifier case accepts a freshly signed token only after full JWKS validation. No live login claim. |
| Untrusted CA / wrong hostname SAN | Actual SSL verification rejects the connection; observe the SSL boundary, not only a generic HTTPX wrapper. Fetcher reports sanitized unavailability; no HTTP request reaches the handler after failed handshake. |
| Redirect / non-200 | Reject relative and unowned-target redirect responses plus an ordinary failure status. The unowned redirect target is never contacted; the original handler records one request. No hidden retry. |
| Identity encoding and bounded body | Reject non-identity encoding, excessive declared size, streamed chunked overflow and truncated declared body through the real HTTP parser. Valid empty/exact-cap transport bodies may be accepted as bytes, but empty/malformed JWKS must never publish provider keys. |
| Header / body inactivity | Finite controlled stalls reach HTTPX read timeout and sanitized unavailable result. Record elapsed observations without a brittle exact wall-clock assertion or promised upper bound. |
| TLS handshake stall | Bounded fixture stalls TLS negotiation; connect timeout produces unavailable. This is not a TCP blackhole or external network measurement. |
| Continuous trickle | Chunks arriving within the read timeout extend beyond a compatible total result-acceptance budget. The actual fetcher rejects observed expiry and the provider publishes no late snapshot. Phase waits and cooperative checks are distinct. |
| Resolver-stub delay | Only a finite, event-controlled test resolver is delayed beyond a synthetic budget, then released to return the owned loopback peer. On return the adapter/provider must reject lateness and release the leader normally. No real DNS cancellation claim or abandoned background call. |
| Ambient state / cookies | Unusable synthetic proxy/CA settings cannot override explicit test trust. Captured requests contain identity encoding and no Authorization or Cookie; fresh clients do not carry a prior response cookie. |
| Cleanup / guard enforcement | On every exercised success/rejection, attempt response/client/transport closure; fixture sockets close, listener/handler threads stop and join, temporary private material is removed, and no owned work remains. Guard tests reject unregistered ports, external peers and database connections before access. |

Do not enumerate all mock-only malformed-input cases again. Unexpected fixture
exceptions fail teardown rather than disappearing in daemon threads. Expected
certificate rejection, peer-close and timeout failures must be distinguished from
unexpected harness failures.

## 5. Timing, concurrency and cleanup rules

Preserve the [approved cooperative policy](cognito-key-provider-design.md#94-approved-mvp-cooperative-timeout-policy):
five seconds is the future MVP result-acceptance budget, **not hard cancellation**.
All twelve constructor inputs remain explicit. Short synthetic values accelerate
finite tests and do not approve the eleven pending deployment settings or establish
production defaults.

Use the same trusted monotonic clock domain for the real adapter and provider.
Do not restart the absolute deadline at adapter entry. For trickle tests, the total
budget must be compatible with connect/read inputs, and the server must continue
long enough to show why phase timeout alone is insufficient. Record observations
and outcome assertions; do not assert that execution always stops exactly at expiry.

Every fixture wait, handler, join and runner has a finite outer bound. Release
controlled stalls explicitly in `finally` blocks and assert teardown completion.
If a fixture hangs or cleanup fails, stop verification and report it. Do not work
around it by spawning replacement providers or abandoning blocked threads. The
existing provider retains its leader slot until the callback returns; its offline
admission/waiter tests remain the authority for that separate behavior.

## 6. Proposed verification sequence after approval

1. Recheck the clean feature branch, current source and installed dependency
   versions. No installations or system/security-setting changes are authorized.
2. Add the isolated tests and guards. Review that all connections resolve only to
   registered loopback peers and certificate verification remains enabled.
3. Run the new module first under a finite runner budget, recording JUnit and
   sanitized observations outside Git. Stop on any isolation or cleanup failure.
4. If it passes, run it with the existing fetcher, provider, verifier and
   current-user schema/service tests. Run the existing 17-case experiment only if
   explicitly included in the later approval, and report it as historical harness
   regression rather than new adapter evidence.
5. Run the broader database-free backend selection, explicitly excluding all
   database-backed modules. Record whether the new controlled module is included;
   do not label a run that includes local sockets as strictly offline. No database
   server or full PostgreSQL suite is part of this proposed local task.
6. Invoke Astra final review, inspect exact source/diff and protected-file hashes,
   check links/whitespace, and record actual pass/fail/skip counts and exclusions.
7. Only after passing verification and review, use the normal primary-only Git
   checkpoint to commit/push task files. Do not merge or delete branches.

No test count or elapsed-time result for this proposed execution is claimed now.
CI results, if subsequently available, must be attributed to their exact commit
and distinguished from local controlled-socket observations.

## 7. Approval requested and explicit non-goals

Requested later authorization: implement the two-file test/report slice and open
short-lived, fixture-owned loopback TLS sockets with ephemeral test certificates
under the guards above. This plan itself does **not** authorize that execution.

Excluded: public DNS or internet/Cognito/AWS requests; AWS resource creation;
production trust-store/proxy changes; new dependencies; local/shared PostgreSQL
access or migrations; real identities; provisioning; `/api/v1/auth/me` or startup
wiring; public read/write authorization rollout; frontend/ML/agent work; dataset
inspection/import/retraining; milestone changes; protected progress/presentation
files; the original dirty backup checkout; provider replacement/recovery machinery.

Public operational-write rollout remains blocked by its existing authentication
and authorization gates. PostgreSQL remains authoritative for roles, restaurant
membership and action permissions. Trusted internal inventory work and deferred
consumer acceptance remain independent of this transport verification proposal.

## 8. Review record

Explorer cross-checked the current adapter, offline tests and historical harness.
Astra pre-plan review found no blockers; its routing terminology, two-layer guard,
trust-store limitation and teardown-order refinements are incorporated. Final
Astra documentation review also found no blockers. Reviews were read-only, with
no independent execution. Primary local link/anchor, whitespace and one-file scope
checks passed. Only this document is created for the current task; no application tests, listener, network
experiment or database operation is performed to prepare it.
