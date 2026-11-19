# RestroPilot commercial design system proposal

Status DESIGNED, grounded in the current React UI. Preserve the distinctive dark
workspace, theme support, blue accents, readable tables and existing layouts.
The audit does not authorize a redesign.

## Existing foundation

Manrope and DM Sans font packages, shared CSS/theme variables, reusable
components, responsive pages and accessibility-oriented tests already exist.
The landing, overview, inventory and Assistant have a recognizable visual
identity. Parallel style layers warrant an inventory before consolidation.
[Theme](../../frontend/src/app/theme.ts) ·
[Styles](../../frontend/src/app/styles.css) ·
[Product UI](../../frontend/src/app/product-ui.css) ·
[Shared components](../../frontend/src/components)

## Proposed interaction rules

| Area | Product rule | Verification |
| --- | --- | --- |
| Account/location context | Display verified restaurant and relevant source/date near results | Switch account/location during a slow request; old facts disappear |
| Navigation | Group common manager tasks and clearly label unavailable/demo features | First-time user finds stock issue and underlying history without explanation |
| Tables | Consistent units, exact quantities, useful sort/filter, bounded paging | Duplicate names, missing values, many rows and narrow viewports |
| Forms | Plain labels, validation beside inputs, preserve recoverable drafts | Keyboard, invalid values, server refusal and retry |
| Status | Distinguish unknown, absent policy, stale, loading, empty and denied | Missing records never become zero or a successful empty report |
| Destructive actions | Explain target/effect, confirm when consequential and show durable result | Retry/uncertain success cannot duplicate effects |
| Notifications | Show actionable issue, affected location, freshness and destination | Failed sync links to diagnosis; do not produce alert floods |
| Loading/errors | Bounded skeleton/loading state, safe errors, accessible retry | Offline, timeout, cancellation and partial dependency failure |
| Date controls | Explicit local date/timezone and valid input guidance | Keyboard/pointer entry, DST, inclusivity, empty and future periods |
| Forecast | Source, cutoff, horizon, units, model version and eligibility | Refuse stale/unsupported data and label controlled demo history |
| Assistant | Visible evidence, available tools and unavailable states | Link opens same authorized record; unsupported question cannot fabricate facts |
| Support/admin | Clear privileged mode, purpose and scope | No accidental unrestricted restaurant access |
| Exports | Explain filters, scope, source and snapshot time | Accessible download flow and expiry/permission errors |

## Accessibility and responsive target

Target WCAG 2.2 AA with manual keyboard, screen-reader and zoom checks in addition
to automated axe checks. Validate contrast, focus visibility/obscuring, touch target
size, reduced motion, error association, status announcements and accessible
authentication. Proposed device checks include laptop, tablet and narrow mobile.
A passing automated scan of one page does not establish whole-product conformance.
[WCAG 2.2](https://www.w3.org/TR/WCAG22/) ·
[WCAG 2.2 additions](https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/)

## Immediate UX gaps

The November 15 rehearsal showed real manager stock and sales, an empty normal
Rice ledger, a scripted Assistant and an unavailable forecast export. The initial
automated sales-date fill produced a validation error; normal keyboard entry
then produced the correct report. Date-control behavior deserves a focused
reproducibility check, rather than treating that first automation result as a
confirmed product bug.

The fresh audit frontend test run failed in multiple workflows. Record the
test/runtime conditions and investigate with Samir before release. Current
visual polish does not settle workflow completeness or data trust.

PR #169 proposes account-oriented dashboard/navigation changes. Review and
integrate its compatible work before revisiting shared shell or account layouts.
[Open PR](https://github.com/sushanthum616/RestroPilot/pull/169)
