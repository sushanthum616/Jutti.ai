# Responsive frontend and color themes

Design checkpoint: October 3, 2026. Branch: `feature/responsive-dashboard-themes`.
Baseline: `256d5d0` on `main` (before this design task).

[Open the interactive before/after comparison](evidence/frontend-themes/index.html).
Select Desktop, Tablet, or Phone, then scroll either screenshot to compare the
same sample data. [Single comparison image](evidence/frontend-themes/comparison.png).

## What improved

| Area              | Before                                                                                | Now                                                                                                                        |
| ----------------- | ------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Themes            | Fixed light surfaces and hardcoded chart colors                                       | Light, Dark, and System choices; shared colors for screens, dialogs, tables, forms, and chart tooltips                     |
| Preference        | No theme preference                                                                   | Saved locally across reloads; System follows device changes; session switching still works with blocked storage            |
| Tablet workspace  | Permanent sidebar at 820px compressed dashboard content                               | Drawer navigation at 1024px and below; full-width workspace with stacked chart panels                                      |
| Phones            | Small labels and compressed controls                                                  | Larger dashboard labels; 44px minimum height on primary shared controls; wrapping headers and metrics                      |
| Dashboard         | Dense metrics and chart labels                                                        | Larger values, readable comparisons, roomier cards and charts, explicit sample-data description                            |
| Navigation        | Off-screen sidebar remained part of narrow-screen markup                              | Native modal drawer; background is inert, Escape closes, focus returns, and desktop resize releases scroll lock            |
| Tables and charts | Some scroll areas could not be reached by keyboard; incomplete expense-chart labeling | Keyboard-focusable finance/forecast/chart-data regions and accessible chart/header labels                                  |
| Accessibility     | Inconsistent focus and theme contrast                                                 | Theme-aware focus rings, visible skip link on focus, contrast fixes, selected chart metric exposed to assistive technology |

Most controls stay the same: reporting period, exports, search, drill-downs, and
existing API workflows retain their behavior. This task changes presentation and
navigation; it does not add revenue calculations, forecasting, or backend endpoints.
The overview screenshots are demo data. Live screens continue to distinguish API
failures, empty states, missing inventory, and exact decimal quantities.

## How to try it

1. Start the frontend with `npm run dev` from `frontend/` and open its printed URL.
2. Use the **Color theme** selector in the top bar. Choose Dark, reload, then choose
   System and change the device's appearance setting.
3. Resize to tablet/phone width. Open navigation, visit a screen, and try Escape
   and keyboard navigation. Scroll tables inside their containers.
4. Open `/dashboard/live` against a configured API to use the existing restaurant
   and explicit-date flow. Demo mode still does not substitute fixture values for
   failed live reads.

## Implementation

- `frontend/src/app/theme.ts` applies root theme tokens before React renders;
  `ThemeSelect.tsx` listens for system and storage changes. The non-sensitive local
  preference key is `restropilot-theme`.
- `frontend/src/app/styles.css` centralizes surface, text, status, focus, and chart
  tokens and adjusts layouts at phone/tablet/desktop sizes.
- `frontend/src/app/Shell.tsx` reuses native `Modal` for compact navigation and closes
  it when crossing the desktop breakpoint.
- `frontend/src/components/Charts.tsx` uses theme-aware grid, axis, tooltip and
  comparison-series colors. Existing exact-value tables remain available.
- `frontend/tests/e2e/themes-responsive.spec.ts` covers system changes, reloads,
  blocked storage, drawer keyboard behavior/resize, contrast, narrow layouts, and
  live summary forms with a large exact currency amount.

## Validation and limits

- TypeScript, ESLint, Prettier, production build, and 244 unit tests passed.
- Full browser suite: 38 desktop/mobile checks passed using installed Chrome.
- Additional existing-workflow run in dark mode: 26 desktop/mobile checks passed.
- New layout checks visit eight workspace routes at 320px and 820px in both
  themes, checking page overflow; automated WCAG 2 A/AA checks cover those routes
  at 320px and the fixture-backed live dashboard at desktop/mobile sizes.
- Visual captures: desktop 1440 × 1000, tablet 820 × 1180, phone 390 × 844.
  Captures wait for fonts and chart animations; before images were captured before
  application edits. All four final overview captures also passed an unrestricted
  axe scan with no reported violations.
- Local browser runs used a temporary Playwright configuration with `channel:
'chrome'` and the repository's existing desktop/iPhone 13 profiles. No packages
  or browsers were installed. Repository CI uses its configured Playwright Chromium.
- Theme-switch contrast assertions use reduced motion to avoid reading an
  intermediate transition color. Other interactions retain the normal animation
  settings, and the app honors reduced-motion preferences.
- API browser checks use intercepted fixtures. No fresh database integration or
  physical-device Safari/Firefox testing was performed for this presentation task.
  Automated accessibility checks are not a full manual accessibility audit.

## Visual evidence

### Desktop, light

![Updated light desktop dashboard](evidence/frontend-themes/after-desktop-light.png)

### Desktop, dark

![Updated dark desktop dashboard](evidence/frontend-themes/after-desktop-dark.png)

### Tablet and phone

[Tablet before](evidence/frontend-themes/before-tablet.png) →
[Tablet after](evidence/frontend-themes/after-tablet-light.png)

[Phone before](evidence/frontend-themes/before-mobile.png) →
[Phone after, dark](evidence/frontend-themes/after-mobile-dark.png)

## Remaining review

Review the visual comparison and try a physical phone/tablet before merging.
PR #57's separate order adapters were still open when this task refreshed main;
this branch starts from main and does not include that unrelated work. No merge,
API deployment, database changes, or changes to AGENTS.md are part of this task.
