# Product interface redesign — October 31, 2026

Requested scope: landing page, dashboard and AI Assistant. Branch
`feature/frontend-product-redesign` builds on the preserved integration checkpoint
`feature/frontend-account-integration` (a5059e8). Review the design diff against
that branch to keep account/report changes separate.

## Reference and design decisions

Reviewed [21st.dev](https://21st.dev/), its
[dashboard collection](https://21st.dev/community/components/s/dashboard),
[Dashboard Sidebar](https://21st.dev/@arunjdass/components/dashboard-sidebar),
[Stats Band](https://21st.dev/@kuratlielia/components/stats-band), and
[AI chat collection](https://21st.dev/community/components/s/ai-chat).
These informed compact navigation, grouped metrics and conversation-first layouts.
No external component source, install script, assets or new dependency was copied.
The local UI UX Pro Max guidance supported responsive/contrast checks.

- Landing: inspired by the user-supplied cinematic React hero reference: oversized
  typography, deep blue illuminated product stage, dimensional mobile preview and
  clearly labeled illustrative balances. Implemented with existing React/CSS; no
  GSAP, Tailwind or shadcn installation. Normal scrolling, visible content by
  default and a reduced-motion fallback replace the reference’s pinned timeline.
- Live dashboard: concise heading, compact restaurant/date controls, a divided
  metric band and linked tool rows. Existing requests and exact values preserved.
- Demo overview: grouped metrics and reduced card decoration. Still sample data.
- Assistant: larger question/composer text, list-style suggested questions,
  quieter context sidebar and source/evidence presentation. Preserves response,
  recommendation, cancellation, retry and evidence-link behavior.
- Shared surfaces: warm neutral light palette, deep charcoal/olive dark palette,
  smaller corner radii and restrained navigation treatment. Removes duplicated
  Live Orders entry from the demo navigation group.

## Validation

404 unit/component tests passed. 42 desktop/mobile browser checks passed:
14 public/dashboard, 12 agent/evidence/failure, 12 account-demo, and four
three-page visual/accessibility checks. Includes WCAG A/AA automated checks,
small-screen horizontal fit, both themes, exact large revenue and error-versus-zero
sales behavior. TypeScript, ESLint, formatting and production build passed.
Desktop landing/dashboard/Assistant screenshots visually inspected. Preview
values are fixtures or controlled responses, not current restaurant evidence.

[Landing](evidence/product-redesign/desktop-landing-light.png) ·
[Live dashboard](evidence/product-redesign/dashboard-light.png) ·
[Assistant dark](evidence/product-redesign/desktop-assistant-dark.png) ·
[Mobile landing](evidence/product-redesign/mobile-landing-light.png)

The preceding account adapter is not connected to real sign-in. No Cognito/AWS,
backend, database, dataset or migration changes are part of this design commit.

## Cinematic landing follow-up

Production build and ESLint passed. All 10 targeted public-page and product
preview browser checks passed on desktop/mobile, with both themes and automated
WCAG A/AA scans. Desktop light and mobile dark captures were visually inspected.
The earlier 404-unit/42-browser result above belongs to the preceding design
checkpoint; those broader suites were not rerun for this landing-only iteration.
Landing previews refreshed. No backend, authentication or data behavior changed.
