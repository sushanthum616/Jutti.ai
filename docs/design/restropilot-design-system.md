# RestroPilot design system: current baseline and proposed rules

Updated November 22, 2026 against main `21fcb7b`.
Status: **current observations plus DESIGNED proposals; no CSS/component implementation in this document**.
[Experience audit](frontend-experience-audit.md) · [Competitive review](frontend-competitive-review.md).

## Identity and existing assets

Preserve the distinctive navy/blue workspace, restaurant-focused language, existing dark/light support and Lucide icon family. Aim for premium restaurant intelligence: warm hospitality in wording and context, precise analytics in quantities/evidence, and predictable SaaS interactions.

Existing assets include feature folders, reusable UI/resource states, native dialogs, lazy routes, command palette, typed API adapters and accessibility-oriented browser tests. Do not rebuild these to make a new design-system claim.

The previous proposal's reference to open PR #169 is historical: its account dashboard is now merged. Earlier rehearsal/test observations in that proposal are superseded for the current frontend baseline by [the dated audit](frontend-experience-audit.md). Historical acceptance records elsewhere remain historical.

## Actual source and resolved visual baseline

[main.tsx](../../frontend/src/main.tsx) imports `styles.css`, `product-ui.css`, `reference-ui.css`, `workspace-depth.css` and `chat-focus.css` after Tailwind, with additional feature CSS. Later declarations and selectors matter. Do not treat the initial green theme in `styles.css` as the final product palette.

These values come from [product-ui.css](../../frontend/src/app/product-ui.css); the dark core values were also checked in computed styles on the rendered dashboard.

| Semantic role | Current light | Current dark |
| --- | --- | --- |
| Canvas | `#f5f7fb` | `#11151d` |
| Surface | `#ffffff` | `#191f2a` |
| Subtle surface | `#f0f3f9` | `#202838` |
| Raised surface | `#e8edf6` | `#2b3547` |
| Primary text | `#182234` | `#edf2fb` |
| Supporting text | `#536176` | `#b1bed2` |
| Border | `#d6deea` | `#3b485e` |
| Primary action | `#2458d3` | `#3563d6` |
| Focus | `#2458d3` | `#a8c4ff` |
| Brand soft | `#e8efff` | `#24385f` |

Success/warning/danger variables already exist in [styles.css](../../frontend/src/app/styles.css). Keep semantic colors for statuses, not ordinary headings or arbitrary data. Green headings in some dialogs and mixed inherited font rules are observable consistency gaps, not justification to remove semantic green from the product.

Rendered dashboard font families included system UI and Manrope. DM Sans and Manrope packages are imported, while later rules switch many elements to system UI. This is an inventory finding; actual font usage/network coverage must be measured before removing assets or selecting a new font.

## Proposed typography

Use one deliberate system, retaining existing packages/stack until a separate implementation decision. Do not introduce another font family.

| Role | Proposed range/use |
| --- | --- |
| Public display | 40–64 px responsive, concise product claim |
| Page heading | 28–40 px, one per page |
| Section heading | 18–24 px |
| Body and form text | 14–16 px |
| Table content | 13–14 px where density permits |
| Supporting metadata | Usually 12–13 px; keep important provenance readable |
| Data values | 24–36 px; tabular numbers where appropriate |
| Labels | Clear sentence case; reserve uppercase tracking for short eyebrows |

These are proposed design choices, not WCAG minimum font sizes. Some current labels measure 11–12 px. Validate hierarchy, contrast, zoom and reflow on actual components before changing the type scale globally.

## Proposed tokens beyond color

| Token family | Proposed convention |
| --- | --- |
| Spacing | 4, 8, 12, 16, 24, 32, 48 px steps; component exceptions documented |
| Radius | 6 px compact controls, 8 px standard controls, 12 px panels, 16 px major entry cards; pills reserved for small status elements |
| Shadows | Minimal surface separation; stronger only for overlays, not every card |
| Icons | Lucide; consistent size/stroke and text labels for meaning |
| Motion | Usually 150–220 ms; never delay data/action for decoration; use existing CSS/GSAP |
| Responsive | Preserve current 1024 px navigation behavior pending evidence; QA at 320, 390, 820, 1280 and 1440 px |
| Layering | Document normal/sticky/header/popover/sheet/toast order; native dialog uses the browser top layer, not a magic z-index |
| State styling | Shared disabled, loading, empty, selected, focus, denied and error variants |

This is a proposal to centralize decisions, not a mandate for a global stylesheet rewrite or a new package.

## Product-state vocabulary

Four independent concepts must remain distinct:

- **Provenance:** saved account records, illustrative sample, historical source, current-recipe estimate or manual what-if.
- **Support:** endpoint/workflow admitted by the selected supported backend, unavailable export, or unsupported integration.
- **Authentication:** signed in, signed out, expired, cancelled or unavailable verification.
- **Authorization:** current verified restaurant membership and role; enforced by the backend.

A healthy server does not prove a feature is supported. A hidden link does not authorize access. A historical source key is not a PostgreSQL restaurant ID. A denied account must never become a successful demo workspace.

| State | Customer presentation rule |
| --- | --- |
| Sample | Visible label on page and inside detached dialogs/evidence |
| Historical | Original source dates, coverage and model context; never imply current demand |
| Signed out/expired | Clear recovery to sign-in; remove prior account facts and pending scoped requests |
| Forbidden | Sanitized denial; do not expose foreign restaurant existence or data |
| Unknown stock | Say unknown; never convert a missing balance to zero |
| Threshold absent | Say not configured; never treat it as a zero threshold |
| Empty history | No recorded movements; do not invent opening entries or offer an unsupported write |
| Uninitialized ledger | Distinguish saved balance from absent ledger/reconciliation |
| Unsupported | Explain current capability boundary and provide a valid destination |
| Dependency unavailable | Preserve safe input, offer appropriate retry; no sample fallback |
| Missing historical export | Stable unavailable explanation; retry cannot create an absent artifact |
| Invalid response | Sanitized product message; no raw HTML, parser/provider/database errors |
| Demo proposal | Explain page-local effect; not a purchase order, persisted approval or stock write |

## Application shell and navigation

Use consistent destination names and one shared description across sidebar, command palette, shortcuts and relevant guide copy. In the current supported profile, make account inventory/report access discoverable. Keep sample and historical exploration visibly separate, with unavailable destinations honestly described.

Do not add fake Management/Finance/Integrations sections to look complete. Retain direct-route recovery and existing regression coverage. Keep developer connection diagnostics outside the main manager journey. Do not build a new permission or capability-discovery framework for the first slice.

The current palette already opens with Ctrl/Cmd+K. Improve its initial focus on the search input before considering a replacement library.

## Dashboard and tables

Lead with page/context, the most important condition, and one useful next action. Reduce repeated sidebar/hero/tab navigation before adding metrics or effects. Comparisons require the same period/source and defensible definitions.

Use semantic table markup, clear numeric alignment and explicit units. Preserve exact decimal values and readable missing-state labels. Search/filter/pagination should state what they cover; a recent-order sample is not a complete sales ledger. Provide exact-value alternatives to charts.

On narrow screens, make horizontal table scrolling discoverable or provide an equivalent detail path. Test long names, large exact amounts, focus, zoom and pagination before claiming mobile table usability.

## Inventory and evidence

Show saved quantity, unit, threshold, status, stock timestamp and the scope of evidence. A threshold gap is `max(minimum − saved quantity, 0)`; that explanatory relationship does not authorize modifying stock or thresholds.

The sample Mozzarella dialog shows 8 kg on hand, 12 kg minimum and separately 18 kg projected requirement / 10 kg projected shortage. The threshold gap is 4 kg. Label the latter projection as illustrative, state source/horizon where known, and do not attribute it to the unavailable takeaway model. If provenance is unknown, say so rather than inventing a forecast.

A dialog must carry its own provenance: the dimmed page's sample banner is insufficient. Do not give a primary write action until the service contract supports it.

## Assistant and forecast

Preserve the Assistant's explicit Scripted demo badge, DEMO RESPONSE labeling, evidence links and local-only history notice. Treat durable conversations, authenticated restaurant tools and live forecasts as separate capabilities requiring acceptance.

In API mode, use confirmed restaurant/date/tool context and safe unavailable/unsupported responses. Recommendations explain evidence and limitations; the language model must not invent values or complete a business write.

For historical results, retain source dates, coverage and model labels. Current forecasts require eligible recent history, service/permission contracts and evaluation. Do not generate, import or activate artifacts as a side effect of UI polish.

## Authentication and onboarding

Use a lightweight shared branded layout for sign-in, callback and signed-out account recovery. Preserve generic safe error boundaries, PKCE/state/nonce checks, in-memory credentials, membership verification and stale-request cleanup. Do not mount an operational shell around unverified account data just for visual consistency.

Invitation instructions remain invitation-only. Future create/join restaurant, setup, POS connection and role selection require the existing onboarding/security milestone decisions. No UI-only auto-provisioning or new role assignment.

## Accessibility and motion

Target [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/) with automated plus manual checks. Verify contrast, semantic headings, forms/errors, focus visibility/obscuring, keyboard access, screen-reader context, zoom/reflow and target sizes. Record which pages/states were actually tested.

Honor reduced motion and remove nonessential animation when requested. [Animation from interactions](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html) is a Level AAA criterion; do not claim all motion guidance is AA. A passing axe page does not establish product-wide conformance.

## Performance and verification gates

[The audit](frontend-experience-audit.md#8-performance-issues-and-measurements) records actual emitted bundle sizes and all fresh failed/passed checks. Keep those distinctions intact.

Proposed field targets follow [Core Web Vitals](https://web.dev/articles/vitals): p75 LCP ≤2.5 s, INP ≤200 ms and CLS ≤0.1. No field speed or 60-FPS claim has been verified. Establish route-level transfer and interaction baselines before setting a harder bundle budget.

For a bounded change: inspect current screen → document problem and proposal → obtain required scope approval → implement narrowly → targeted checks → broader regression when warranted → inspect settled desktop/tablet/mobile screenshots → Astra review for substantial changes → task-only Git review. Retain failing baseline evidence and distinguish controlled fixtures from live service acceptance.

## Review and ownership

Samir remains the frontend teammate; the primary session coordinates the requested audit and later authorized work. Sushant owns backend membership/data contracts, Swagat model/data lineage, and Ronish scoped tools/evidence. Shared changes should have clear ownership and avoid concurrent edits.

Astra reviewed the direction and actual captures, recommended preserving the identity, and narrowed the first task to supported-workspace navigation/entrypoints. The mobile loading capture was replaced with settled evidence; broad mobile/a11y claims remain withheld. No redesign, new dependency, application change or database operation is approved by this document.
