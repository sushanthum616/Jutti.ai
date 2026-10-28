# Dashboard workspace layout — October 27, 2026

Branch: `feature/dashboard-workspace-layout`, based on `origin/main`.

## Changes

The live dashboard now uses an editorial heading and an asymmetric report layout.
Restaurant and date controls share a compact left column; the right column puts
recorded revenue first in a teal feature card, followed by completed orders and
a link to Live Orders. The link opens the Orders screen; it does not apply the
sales report's dates as Orders filters. Restaurant selection remains shared.

Numbered inventory, usage and shortage shortcuts have distinct surfaces and
larger icons. On narrow screens the report controls and results stack, and tool
cards become compact horizontal rows. Light and dark themes reuse existing
semantic tokens. Decorative artwork is hidden from assistive technology; reading
order matches the displayed revenue/order sequence.

The UI UX Pro Max skill informed the modular, asymmetric grid. Its initial
marketing-oriented design-system result was unsuitable; the narrower style
search returned Bento Box Grid guidance. Existing typography and palette were
retained. No charts, trends, metrics, or restaurant data were invented.

## Validation

- 11 existing live-dashboard component tests pass.
- 8 desktop/mobile browser tests pass, including explicit date requests, exact
  large monetary values, error versus zero-sales results, tool navigation,
  restaurant selection retention, and the new Live Orders link destination.
- Both themes checked for horizontal fit and WCAG A/AA automated accessibility
  at 375, 768, 1024 and 1440 pixels with reduced motion.
- TypeScript, ESLint, formatting and production build pass.
- Desktop light and mobile dark screenshots visually inspected.

Screenshots use intercepted test responses, not live database evidence. This is
a frontend layout change; API behavior, authentication, datasets and migrations
are unchanged. The separate account-demo PR remains separate.

[Desktop light](evidence/dashboard-workspace/desktop-light.png) ·
[Mobile dark](evidence/dashboard-workspace/mobile-dark.png)
