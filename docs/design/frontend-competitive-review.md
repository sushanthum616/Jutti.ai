# Frontend competitive and design-system review

Reviewed November 22, 2026. Status: **research for the experience audit; no dependency adoption or redesign**.
[Audit and priorities](frontend-experience-audit.md) · [Design system](restropilot-design-system.md).

## Method and limits

Research used official public product, help and documentation pages plus upstream open-source repositories. We did not sign in to competitor products, perform comparative usability/performance tests, or verify vendor ROI claims. A documented feature is evidence of a pattern, not proof that RestroPilot implements it. Publication dates are not inferred from crawl dates.

The following are design inferences from those sources. Borrow clarity and interaction patterns, not branding, proprietary screens or code.

## Restaurant products

| Product and official evidence | Observed/documented pattern | RestroPilot application |
| --- | --- | --- |
| [Toast reporting](https://support.toasttab.com/en/article/Reporting-Best-Practices-Reports-to-Use-After-Your-First-Day-on-Toast?lang=en_US), [custom reports](https://support.toasttab.com/en/article/Create-Custom-Reports-for-Toast-POS?lang=en_US) | Daily sales context, time comparisons and configurable report tables/charts | Put period/source next to figures; drill into admitted records. Do not imply absent authenticated sales routes exist |
| [Restaurant365](https://www.restaurant365.com/switch-to-r365/) | Operations/accounting/inventory presented as one connected platform with location detail | Make the supported journey coherent before adding more modules |
| [MarginEdge customer workflow](https://www.marginedge.com/case-study/tonic-at-quigleys-restaurant) | Invoice and back-office workflow connected to inventory/cost visibility; source is a vendor-hosted customer story | Preserve evidence behind quantities/costs; do not copy outcome claims or imply purchasing is implemented |
| [MarketMan platform](https://www.marketman.com/platform) | Inventory, receiving, purchasing, recipes and suppliers organized as related tasks | An ingredient detail should explain stock, cause and next supported action; future receiving needs an approved write contract |
| [7shifts labor budget](https://kb.7shifts.com/hc/en-us/articles/4417514442771-Use-the-Labor-Budget-Tool-to-plan-labor-costs) | Distinguishes estimates/actuals and depends on permissions/integrations | Explicitly distinguish saved stock, threshold gap, what-if demand and model forecast |
| [Square for Restaurants](https://squareup.com/us/en/point-of-sale/restaurants/pricing) | Feature presentation separates checks, service sections, sales and shift context | Organize around manager tasks and business dates. This is public feature evidence, not a pricing recommendation |
| [Lightspeed reports](https://resto-support.lightspeedhq.com/hc/en-us/articles/226305787-About-reports-and-data), [Advanced Insights](https://k-series-support.lightspeedhq.com/hc/en-us/articles/7625714308763-About-Advanced-Insights) | Summary graphs, underlying tables/export, permission/module-dependent availability | Do not show unavailable destinations as operational; keep accessible exact-value alternatives |
| [TouchBistro reporting](https://restaurantsuccess.touchbistro.com/features/reporting-analytics/) | Public product page presents sales/menu reporting and accessible business insight | Use explicit date/timezone and stable filters; add saved views/exports only where real contracts support them |

These pages describe product capabilities and workflows. The older MarginEdge press kit and historical TouchBistro release PDF were not used as evidence of current UI design. TouchBistro's specific help article returned a CSS/loading error during direct verification, so its table entry relies on the accessible official product page, not unverified help-page details.

## Modern SaaS products

| Product and official evidence | Pattern worth studying | Application and boundary |
| --- | --- | --- |
| [Stripe Dashboard](https://support.stripe.com/questions/using-the-stripe-dashboard) | At-a-glance overview appropriate to account context | Few trustworthy metrics; distinguish sample from authenticated information |
| [Linear projects](https://linear.app/docs/projects) | Outcome-oriented grouping and predictable views | Manager-language destinations instead of engineering layers |
| [Ramp expenses](https://ramp.com/expense-management/) | Spend categories, exceptions and review context | Useful future expense drill-down; not evidence RestroPilot finance is reconciled |
| [Vercel deployments](https://vercel.com/docs/deployments/managing-deployments) | Filters/status lead to detail, logs and diagnosis | Preserve restaurant/date filters into evidence; make unavailable state actionable |
| [Notion project views](https://www.notion.com/de/help/guides/project-management-that-evolves-with-your-team) | Different saved views over one underlying source | Consider saved inventory filters later, without duplicating datasets |
| [Slack search](https://slack.com/help/articles/202528808-Search-in-Slack-Search-in-Slack-), [Canvas](https://slack.com/help/articles/203950418-Use-a-canvas-in-Slack) | Search scoping, result-type filters and contextual information | Current palette already exists; improve destination clarity/focus before adding universal data search |
| [Intercom assignment/views](https://www.intercom.com/help/en/articles/6561699-assign-conversations-to-teammates-and-teams), [permissions](https://www.intercom.com/help/en/articles/176-teammate-permissions-how-to-control-workspace-access) | Saved views, information density and role-aware actions | Inventory attention view should have a clear purpose; frontend visibility must not replace server authorization |
| [Retool app builder](https://docs.retool.com/build/apps/concepts/app-builder) | Preview, underlying data and publishing access are distinct | Keep developer diagnostics away from the main manager journey; do not introduce a second application framework |

## Open-source systems and library decisions

Licenses below are upstream research notes, not a legal review of installed versions, copied code or transitive dependencies. No new package, component code, template or skill was installed/copied. Exact bundle costs require an actual RestroPilot build and import graph; no generic “tiny” size claims are used.

| Project / official source | Upstream license and maintenance evidence | Accessibility / cost / decision |
| --- | --- | --- |
| [TanStack Table](https://github.com/TanStack/table), [activity](https://github.com/TanStack/table/commits) | MIT; dated upstream activity was available during research | Headless behavior still needs semantic markup/keyboard testing. DEFER; current small tables do not establish a new dependency need |
| [Recharts](https://github.com/recharts/recharts), [releases](https://github.com/recharts/recharts/releases) | MIT; active upstream release history, including prereleases | Already in this project. KEEP; chart data alternatives and per-chart keyboard testing remain application responsibilities. No reason to adopt a prerelease |
| [Radix Primitives license](https://github.com/radix-ui/primitives/blob/main/LICENSE), [changelog](https://github.com/radix-ui/website/blob/main/data/primitives/docs/overview/releases.mdx) | MIT; dated accessibility/interaction and tree-shaking fixes in upstream changelog | Accessible primitives do not guarantee composed-app conformance. DEFER; native dialog and current components already cover audited interactions |
| [cmdk](https://github.com/dip/cmdk), [license](https://github.com/dip/cmdk/blob/main/LICENSE.md) | MIT; exact latest release/commit date not established in this pass | DEFER; an existing Ctrl/Cmd+K palette already works. Improve its initial focus and labels first |
| [React Hook Form](https://github.com/react-hook-form/react-hook-form), [package license](https://github.com/react-hook-form/react-hook-form/blob/master/package.json) | MIT; exact latest release/commit date not established in this pass | DEFER pending a measured complex-form need; preserve current Zod/typed validation |
| [Motion](https://github.com/motiondivision/motion), [README/license](https://github.com/motiondivision/motion/blob/main/README.md) | MIT; exact latest release date not established in this pass | DO NOT ADD for this slice: duplicates existing GSAP/CSS motion responsibilities |
| [React Aria / Spectrum license](https://github.com/adobe/react-spectrum/blob/main/LICENSE), [release history](https://react-aria.adobe.com/releases/) | Apache-2.0; dated official component release history available | Useful accessibility research. DEFER adoption; measure integration/import cost and verify actual interaction requirements first |

Existing React Router, Lucide, Recharts, Zod, GSAP, native dialogs and shared state components cover most immediate recommendations. Audit their installed lockfile/version/licenses separately before any commercial release; upstream research is not a substitute.

## Patterns to adopt without library churn

1. Show restaurant, data source and period next to results.
2. Lead with the condition needing attention, then the evidence and one supported action.
3. Use one vocabulary and destination definition across sidebar, palette and shortcuts.
4. Preserve exact quantities and explicitly separate unknown, absent policy, stale and unavailable.
5. Distinguish actual, illustrative, estimated and historical information at the point of use, including inside dialogs.
6. Make recovery specific without exposing parser, provider, database or token details.
7. Keep desktop tables efficient and give keyboard/mobile users an obvious detail path.

## What not to copy

Do not add competitor navigation groups for unimplemented purchasing, labor, billing or multi-location features. Do not add notifications that cannot be grounded, fake forecasts, dummy integrations or busy animation. Avoid cloning competitor aesthetics or importing a second UI/animation/chart stack to obtain a different visual style.

## Accessibility and performance references

- [WCAG 2.2](https://www.w3.org/TR/WCAG22/): target AA with automated and manual checks; no conformance claim is made here.
- [Animation from interactions](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html): interaction-animation criterion is Level AAA; reduced-motion support is also a product preference/safety requirement, not a blanket AA claim.
- [Core Web Vitals](https://web.dev/articles/vitals): proposed p75 targets LCP ≤2.5 seconds, INP ≤200 ms, CLS ≤0.1, assessed by device. No field metrics were measured during this audit.

## Decision

Retain RestroPilot's current navy/blue identity and stack. The first implementation recommendation is the bounded supported-workspace navigation/entrypoint task in [the audit](frontend-experience-audit.md#exactly-one-first-implementation-recommendation). It improves trust and expo reliability before decorative redesign. Large redesign, package adoption and new product capabilities need their own scoped proposal and approval.
