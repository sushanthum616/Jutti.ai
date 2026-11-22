# RestroPilot frontend experience audit

Assessed November 22, 2026 against main `21fcb7b85627511f119586e583783d9d3a860758`.
Status: **audit and proposed priorities; no frontend implementation approved by this document**.
[Competitive review](frontend-competitive-review.md) · [Design system](restropilot-design-system.md).

## Evidence and boundaries

The primary session inspected current source, ran checks, and inspected the actual UI. Explorer inspected the same GitHub revision because the active checkout was inaccessible from its ordinary sandbox. Researcher used official public sources. Astra inspected 13 initial captures and reviewed the supplied source/test evidence; it did not independently reproduce tests.

This audit ran the existing frontend with labeled demo data and account-report mode, using only public development identity configuration. No backend/database service was started for this audit. Legacy live pages therefore showed disconnected-service states. Separately, the supported backend's exact allowlist establishes that most legacy resource routes are absent even when that backend is running. Do not conflate those two findings.

The November 21 rehearsal observed a real Demo Manager account, its own low-stock report, empty Rice history, and signed-out pages withholding facts. That earlier evidence was not repeated or turned into a two-account acceptance claim here. No real authentication credentials were entered for this audit. No data was seeded, renamed, imported, replaced, or retrained.

### Fresh verification

| Check | Result | Interpretation |
| --- | --- | --- |
| Targeted account/report/workflow unit tests | **52 passed** in three files | Controlled frontend behavior |
| Full unit/component run, one worker | **628 passed, 1 failed; 629 total, zero pending** | Baseline is not fully green |
| Isolated failed-file reproduction | **11 passed** | Does not erase the full-run failure or establish its cause |
| Existing theme/responsive browser file, one worker | **10 passed, 2 failed; 12 cases, zero skipped** | Controlled browser fixtures; not live Cognito/PostgreSQL |
| TypeScript project check | Passed | Existing source, no type changes |
| Vite production bundle build | Passed | Temporary output outside Git; not a deployment |
| Default repository-wide ESLint | Failed: **8,018 errors** in pre-existing generated browser-report JavaScript | Local lint exclusions/reproducibility issue |
| Tracked source/config/tests ESLint | **111 files, zero errors/warnings** | Narrower result, reported separately |

The unit failure was the first `Live dashboard reporting` explicit-date/exact-metric case in [liveDashboard.test.tsx](../../frontend/tests/liveDashboard.test.tsx), with a roughly 5.27-second duration and `STACK_TRACE_ERROR`. Its file passed in isolation without code or timeout changes; the cause remains unestablished. The browser failures were the dark responsive screen loop waiting for `h1`, and the system-theme/reload case waiting for the theme selector. Both reported elements not found within five seconds. No tests were removed, assertions weakened, or timeouts raised.

Default lint traversed ignored `playwright-report-agent/` and related generated report assets not covered by [eslint.config.js](../../frontend/eslint.config.js). Those files were preserved. The narrower check selected Git-tracked JS/TS files; it must not be described as a passing default lint run.

## 1. Current frontend inventory

[Routes](../../frontend/src/app/App.tsx) and [navigation](../../frontend/src/app/Shell.tsx) define these distinct experiences. “Implemented UI” is not acceptance of its backend integration.

| Surface | Actual data/behavior | Disposition |
| --- | --- | --- |
| Landing `/` | Public product story and labeled examples; links include legacy live destinations | KEEP identity; IMPROVE entrypoints and first-fold clarity |
| Sign-in `/login` | Real provider handoff and separate demo entry | KEEP; polish recovery consistency |
| Invitation `/register` | Instructions and copyable invitation request, not self-service provisioning | KEEP honesty; clarify invitation ownership |
| Callback `/auth/callback` | Validates transaction; direct entry without one shows generic recovery | IMPROVE lightweight branded layout |
| Account `/account`, `/dashboard` | Verified membership and gated inventory overview; outside main Shell | KEEP logic; IMPROVE continuity |
| Account simulation `/account-demo` | Explicitly fictional, page-local account exercise | KEEP isolated; not the expo sign-in proof |
| Overview `/dashboard/demo` | The Olive Table sample period, revenue and order summaries | KEEP; IMPROVE hierarchy and destinations |
| Sales `/dashboard/live` | Legacy completed-sales adapter and explicit dates; unsupported by normal protected backend | IMPROVE availability labeling; not a current supported live promise |
| Orders `/orders` | Illustrative recent-order sample, filters, pagination and detail | KEEP as demo |
| Orders `/orders/live` | Legacy saved-order reads, no completion/cancellation UI | IMPROVE availability labeling |
| Inventory `/inventory` | Ten sample ingredients, attention filter and detail dialog | KEEP; IMPROVE detail provenance |
| Inventory `/inventory/live` | Legacy ingredient/balance adapter | IMPROVE availability labeling |
| Reports `/inventory/reports` | Account-scoped low stock and movement history; sign-in required in selected mode | KEEP as principal supported operational destination |
| Usage `/inventory/consumption` | Completed-order/current-recipe estimate, explicitly not a stock deduction | KEEP semantics; unsupported by current normal backend |
| Shortages `/inventory/shortages` | Manual what-if plan, explicitly not ML/reservation/purchasing | KEEP semantics; unsupported by current normal backend |
| Finance `/finance` | Sample profit/expense presentation, not reconciled live finance | KEEP demo; label destination consistently |
| Menu `/menu` | Sample contribution/margin cards and details | KEEP demo; label destination consistently |
| Forecast `/forecast` | Historical export consumer; current forecast explicitly unavailable | IMPROVE missing-export/error handling |
| Assistant `/assistant` | Selected mode is scripted demo, evidence links and page-local decisions; separate API mode exists | KEEP evidence UX; do not call it authenticated restaurant-scoped AI |
| Connection `/connection` | Development diagnostics against legacy APIs; some readiness copy is stale | MOVE out of primary customer journey; update copy when implemented |

The normal backend exposes only public health, account context, same-restaurant low-stock and ingredient-history GETs. Sales, orders, writes, waste report, forecasting and agent ingress are outside that surface. See [read-pilot contract](../authenticated-read-pilot.md). A visible waste-report control is not proof that its endpoint is admitted.

No separate working commercial team, settings, supplier, purchasing, integration-management, billing or organization-switching screen was established. Do not add navigation for these merely to fill the shell.

## 2. Strongest screens

- The dark inventory table is readable, uses consistent units, offers search/category/attention filtering, and opens an inspectable ingredient detail.
- Sign-in has a clear real-account versus demo choice and restaurant language. Invitation copy honestly explains the manual process.
- The Assistant has a distinctive conversation layout, explicit scripted-demo labels, evidence cards and local-only history/decision explanations.
- Account reports preserve unknown stock, absent thresholds and uninitialized reconciliation instead of manufacturing zero balances.

These are assets to polish. No evidence supports replacing the frontend framework or rebuilding all screens.

## 3. Weakest screens

The weakest experience is the transition between modes and capabilities. Prominent sidebar, hero, command-palette and landing links lead into legacy live routes that the supported backend does not serve. The connection page still describes old restaurant-list integration as available.

The forecast page showed a raw `Unexpected token '<' ... is not valid JSON` parsing message because the expected local export was absent and the development server returned HTML. The callback failure screen has sparse standalone text, visually disconnected from sign-in. The signed-out account is functional but has little product navigation.

## 4. UX inconsistencies

- “Orders,” “Order book,” “Live orders” and “View orders” describe overlapping destinations with different capabilities.
- The overview repeats navigation in sidebar, hero shortcuts and a tab-like row. That row mixes a selected review destination with links to other pages.
- Finance and Menu performance have sample labels on-page but no demo qualifier in their navigation names.
- The command palette already exists; it repeats the same availability ambiguity and initially focuses Close rather than Search.
- Demo notifications and proposal actions are local illustrations. Their appearance must not imply a persisted business operation. The sample inventory footer also says “Stock status supplied by the service”; qualify that copy alongside the ingredient dialog.
- “Create account” leads to invitation instructions, not automatic restaurant/account creation.
- Account membership, a legacy restaurant picker, historical source namespaces and the Assistant's server-configured scope are different authorities. A coherent UI must explain rather than merge them.

## 5. Visual inconsistencies

Preserve navy/blue surfaces and Lucide icons. The rendered inventory detail and modal headings still use green legacy accents while the main workspace uses blue actions. Computed dashboard fonts included system UI and Manrope. Six global CSS layers are imported before feature styles, so checking only the first token definition gives the wrong final palette.

The overview's large hero places actions and navigation ahead of much operational information, especially on mobile. Several secondary labels measured 11–12 px; this is a readability/zoom target, not by itself a WCAG failure. Reduce decorative hierarchy before adding motion or more panels.

## 6. Accessibility gaps and strengths

Existing strengths include skip links, labeled navigation/forms, native dialogs, focus restoration, skeleton status announcements, alert/retry states and chart data alternatives. The tablet drawer closed with Escape and returned focus to Open navigation during manual inspection.

Existing axe checks use `wcag2a` and `wcag2aa` tags; that is not a complete WCAG 2.2 AA assessment. The fresh browser file was not entirely green, and a failed loop cannot establish that every later page was scanned. Manual screen-reader, 200% zoom, reflow, focus-obscuring, target-size and full contrast checks remain pending. Sample modal provenance must be available to assistive technology inside the dialog.

[WCAG 2.2](https://www.w3.org/TR/WCAG22/) is the target. Reduced motion is a product requirement; do not mislabel every animation preference as a Level AA criterion.

## 7. Responsive gaps

Manual inspection covered 1440×1000 desktop, 390×844 mobile and 820×1180 tablet in dark/light modes where recorded. Dashboard and populated inventory first-fold captures fit the observed mobile page width; a full inventory capture was also retained. This does not prove every table column, horizontal scroll affordance, long label or touch action is usable.

The mobile inventory capture was corrected after Astra identified a transient loading frame. A settled table and View Mozzarella control were explicitly awaited. The final retained mobile evidence is the populated full-page capture; file 15 is an alias of file 23 after the viewport capture remained a loading frame. Tablet navigation's modal/focus behavior worked. Remaining checks include 320 px, long names/quantities, zoom, the populated history pagination experience and all denied/expired states. The partially failing automated run remains the broader regression gate.

## 8. Performance issues and measurements

Route components are already lazy-loaded. Existing charts, fonts and GSAP must be measured before proposing replacements.

| Emitted production asset | Raw kB | Gzip kB |
| --- | ---: | ---: |
| Main JavaScript entry | 403.90 | 123.00 |
| Global CSS entry | 125.82 | 26.87 |
| Landing route JavaScript | 168.32 | 60.54 |
| Lazy Cartesian chart chunk | 343.77 | 100.06 |

These are individual build-output sizes, not total page transfer or field performance. Multiple font subsets were emitted; no unused-font or render-blocking claim was proven. Parallel CSS layers warrant targeted consolidation, not a wholesale rewrite.

Lighthouse, LCP, INP, CLS and frame-rate measurements were not run. Proposed field targets are p75 LCP ≤2.5 s, INP ≤200 ms and CLS ≤0.1, segmented by device, following [web.dev](https://web.dev/articles/vitals). Do not claim 60 FPS or production speed from screenshots or a successful build.

## 9. Competitor design observations

Restaurant tools emphasize an actionable overview, explicit location/time context, inventory receiving/counting, and drill-down to records. Useful patterns include Toast's time comparisons, 7shifts' distinction between estimated and actual figures, and Lightspeed's permission-aware report availability.

[The competitive review](frontend-competitive-review.md) links all eight requested restaurant products and distinguishes official marketing/help evidence from hands-on inspection. No competitor's claimed business outcomes or production performance were verified.

## 10. SaaS design observations

Stripe supports the at-a-glance overview pattern; Linear demonstrates outcome-oriented navigation; Vercel connects status/filtering to details; Intercom demonstrates saved views and column controls. RestroPilot can adopt clarity and predictable interaction without copying styling or importing every feature.

A command palette, saved views or notification center should solve a verified need. The current command palette, themes and skeletons already exist and are not new-work recommendations.

## 11. Component architecture issues

Keep React/TypeScript, feature folders, typed API adapters, Zod validation, shared resource states and request cancellation. [useResource](../../frontend/src/hooks/useResource.ts) clears old data while a different request is pending; [RestaurantProvider](../../frontend/src/app/RestaurantProvider.tsx) resets selection with session revision; protected reads use verified account scope.

[Shell](../../frontend/src/app/Shell.tsx) mixes navigation, mode-specific context, guide, search and notifications. A shared destination description is the first useful extraction. Do not replace this with a new global-state library, authorization system or backend discovery API.

The CSS import order in [main.tsx](../../frontend/src/main.tsx) and overlapping global/feature styles create an ownership risk. Consolidate by bounded component only after visual regression coverage is reliable.

## 12. Design-system gaps

Color variables and reusable components exist, but typography, spacing, radii, motion and overlay conventions are not one authoritative system. Current effective colors and proposed scales are separated in [the design-system document](restropilot-design-system.md). State language also needs a consistent vocabulary for sample, historical, authenticated, unsupported, disconnected, empty, unknown and denied.

## 13. Expo demo-flow assessment

A full live sales → inventory → forecast → authenticated Assistant story is not currently established. The reliable baseline is an explicitly labeled sample journey. The authenticated inventory report can be a separate segment when an approved session is available.

An unavailable historical export must not be fabricated or generated as an incidental UI task. Live sales, forecast, write and scoped-agent acceptance remain independent engineering work. A 90-second flow below is a proposed rehearsal, not an already measured completion time.

## 14. Recruiter ten-second assessment

The brand, navy workspace and Assistant styling look deliberate. The first landing fold's “Run the service. Know the details.” does not immediately establish restaurant operations, data provenance or a concrete working capability. A concise restaurant-intelligence description and one clear entry into an actually supported journey would communicate more than another animation.

This is an expert design assessment, not a recruiter usability study. Do not imply every sample card is a connected live feature.

## 15. Screens requiring redesign

No whole-screen rebuild is justified yet. Candidate bounded redesigns, after approval, are navigation/entrypoint hierarchy and the standalone account/callback recovery layout. Preserve working report and authentication logic. Defer broad dashboard, Assistant or landing reconstruction until a measured journey shows it is needed.

## 16. Screens requiring only polish

Inventory list/detail, demo orders, finance/menu samples, login, invitation instructions and Assistant evidence presentation need small consistency/provenance improvements. Historical forecast first needs a safe unavailable state and an approved export-delivery decision. Supported report history needs clear uninitialized/empty wording, not invented ledger entries or an unsupported write CTA.

## 17. Recommended visual identity

**Premium restaurant intelligence:** navy/near-black workspace, restrained blue primary action, warm hospitality language, clear numerical hierarchy and semantic status colors. Retain both existing themes; use dark as the expo default. Preserve one Lucide icon family. Avoid neon, excessive gradients, new font families, decorative waits and a second motion/chart framework.

## 18. Top ten frontend improvements

P0 means expo-critical product clarity/reliability, not a confirmed security vulnerability.

| Order | Priority | Improvement | Definition of done |
| --- | --- | --- | --- |
| 1 | P0 | Supported-workspace navigation and entrypoints | Sidebar, palette, quick links and relevant guide consistently distinguish supported account reads, demo, historical and unsupported destinations |
| 2 | P0 | Safe historical-export unavailable/error handling | Missing/malformed export never reveals raw parser/HTML errors; no invented prediction |
| 3 | P0 | Ingredient-detail sample/projection provenance | Sample badge inside dialog; minimum gap distinguished from illustrative demand shortage/source/horizon |
| 4 | P0 | Repeatable frontend release checks | Investigate full-run/browser failures and generated-report lint exclusions without hiding baseline failures |
| 5 | P0 | Branded auth/account recovery | Lightweight shared layout, clear return/retry, unchanged transaction/membership validation |
| 6 | P0 | Strong first-fold product explanation | Restaurant purpose and one honest next action understandable without narration |
| 7 | P1 | Dashboard information hierarchy | Attention condition and relevant metric precede repeated navigation/decorative area |
| 8 | P1 | Keyboard, zoom and table/detail usability | Purposeful initial dialog focus; measured contrast/reflow/targets and usable long-data states |
| 9 | P1 | Bounded token/component consolidation | Shared semantics, fewer conflicting overrides, retained visual/interaction checks |
| 10 | P2 | Scoped evidence/advanced workflow polish | Clear restaurant/date/tool sources, safe contextual actions and measured rehearsal; only when contracts support them |

## 19. Proposed demo story

Use **The Olive Table sample workspace**, already present. Do not rename or seed the development database.

Suggested 90-second plan: 10 seconds explain the sample period → 15 seconds overview → 20 seconds inventory attention → 20 seconds Mozzarella detail/evidence → 15 seconds scripted Assistant → 10 seconds explain what is live, historical and next. Time it before promising this duration.

The sample minimum comparison is 8 kg available, 12 kg minimum, a **4 kg gap**. The current detail dialog separately shows 18 kg projected requirement and 10 kg projected shortage; those are illustrative demand figures, not the same calculation and not output from the unavailable historical model. Clarify that provenance before relying on the dialog in an expo story.

The recent-orders sample is not a complete revenue ledger. Do not force its totals to equal the overview's period summary. The real Demo Manager/Rice report is a different synthetic restaurant and should be introduced as a separate authenticated segment, never silently blended into Olive Table's data.

Show historical results only if the approved export is actually supplied and validated. Until then, explain the unavailable state. No fake forecast or live-AI claim.

## 20. Prioritized frontend roadmap

| Level | Outcome | Implementation order/dependency |
| --- | --- | --- |
| P0 — Expo | Honest supported journey, safe errors, stable checks and coherent recovery | Items 1–6 above; coordinate with Samir; retain backend M1 gate |
| P1 — Commercial MVP | Consistent account/restaurant experience, complete authorized task, accessible tables/forms and repeatable quality | Requires approved onboarding/write/read contracts and M1 two-account acceptance |
| P2 — Premium/enterprise | Saved views, scoped search, contextual evidence drawer, meaningful alerts/exports | Only after customer need, service support and measured cost/accessibility |

Order is dependency-based, not a promised number of days. This audit does not change the enterprise milestone sequence or authorize large implementation.

## Exactly one first implementation recommendation

**Supported-workspace navigation and entrypoints.** Create one shared description of existing destinations and consume it in sidebar, command palette, overview/landing shortcuts and relevant guide copy. Keep provenance, backend support, authentication and authorization as four distinct concepts. Visibility is never access control.

Likely components: [Shell](../../frontend/src/app/Shell.tsx), [DashboardPage](../../frontend/src/features/dashboard/DashboardPage.tsx), [LandingPage](../../frontend/src/features/public/LandingPage.tsx), shared destination metadata, and their existing tests.

Acceptance: protected Inventory reports is discoverable and accurately requires sign-in; sample/historical labels agree across entrypoints; unsupported legacy reads are not advertised as usable live operations; direct URLs remain recoverable; no sample fallback for failed account access; no source/data/API changes beyond the separately approved frontend slice. Verify the known default configuration and any existing configuration actually affected. Do not invent a deployment/permission matrix or delete features. Coordinate shared ownership with Samir before implementation.

## Capture and review register

Twenty-three real UI image files (22 distinct images, including the settled mobile full-page alias) were retained in the local audit bundle, outside Git. Key files: `01-dashboard-desktop-dark.jpg`, `02-inventory-desktop-dark.jpg`, `03-ingredient-detail-demo.jpg`, `06-forecast-historical.jpg`, `08-assistant-scripted-evidence.jpg`, `10-account-signed-out.jpg`, `11-login.jpg`, `12-landing.jpg`, `14-dashboard-mobile-dark.jpg`, corrected `15-inventory-mobile-light.jpg`, `16-tablet-navigation-light.jpg`, `19-command-palette.jpg`, `21-callback-without-transaction.jpg`, `22-dashboard-desktop-light.jpg`, `23-inventory-mobile-full.jpg`. Each file is a captured application state, not a proposed/fake interface. No signed-in customer/private data is included.

Astra corrections incorporated: tighten the first task; distinguish support/provenance/authentication/authorization; correct mobile loading evidence; call out ingredient projection provenance; retain failed check results; avoid WCAG/60-FPS/production-ready claims; use lightweight auth recovery; treat the proposed 90-second story as unmeasured. This is an audit approval, not product release acceptance.
