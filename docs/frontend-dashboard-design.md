# Dashboard remodel — October 24, 2026

Branch: `feature/dashboard-remodel`, based on `origin/main` at `dbfb857`.
The separate live Orders PR #124 remains independently reviewable.

## Design direction

Applied the user-requested [UI UX Pro Max skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/main/.claude/skills/ui-ux-pro-max), installed locally through Codex's skill installer.
Read its SKILL.md, web quick reference and professional-rules scope notice.
Local searches: `restaurant operations dashboard --design-system`, then the
narrower `analytics dashboard --design-system`, and
`accessible dashboard layout --stack react`.

The first generated marketing pattern did not fit an operational workspace.
The second search's data-focused style was relevant, but its marketing sections,
blue palette, replacement fonts and optional chart effects were not adopted.
The implementation uses the skill's hierarchy, semantic-token, responsive,
keyboard and contrast guidance with RestroPilot's existing visual identity.
No search output was treated as project requirements or live business evidence.

## What changed

- Live dashboard becomes a clear restaurant → reporting dates → sales results flow.
- Restaurant/date panels use a two-column desktop grid and a single column below 760px.
- Before selection, an explanation replaces blank space; before submission,
  guidance explains how to load a report without showing fabricated zero metrics.
- Existing exact revenue/order values receive stronger typographic hierarchy.
- Three linked cards lead to saved inventory, estimated usage and manual shortages.
- Sidebar separates live operations from exploration/demo screens, retaining routes.
- Existing green/coral theme tokens, bundled DM Sans/Manrope fonts and Lucide icons
  are reused. No dependencies, fonts, backend logic, API contracts or data changed.
- New rules are scoped to the dashboard. Buttons/selects retain visible labels,
  focus treatment and at least 44px target height; motion respects user preference.

## Verification and limits

TypeScript, ESLint, formatting, build and 351 unit/component/contract tests passed.
Existing dashboard checks cover exact large values, explicit dates, zero versus
unavailable, errors/retry and restaurant changes. Browser coverage additionally
checks guidance states, tool destinations, retained selection, light/dark contrast
and horizontal fit at 375, 768, 1024 and 1440 pixels. All 26 selected regression
browser checks and four new remodel checks passed using installed Chrome.
[Desktop light](evidence/dashboard-remodel/desktop-light.png) and
[mobile dark](evidence/dashboard-remodel/mobile-dark.png) screenshots were visually
inspected. Screenshots use controlled responses, not live database evidence.

The live screen still reports only completed-order count and recorded revenue.
It does not claim trends, profit, refunds, tax, ML forecasts or current stock health.
Dates are never guessed from the present day; data and migration holds remain.
The demo overview remains illustrative, and authentication remains separate work.

## Vibrant palette follow-up

The user requested a more vibrant treatment. Shared tokens now use richer teal
actions, mint surfaces, warm coral/peach navigation accents and deeper blue-teal
dark surfaces. Semantic warning/error colors remain distinguishable. The usage
shortcut uses a warm accent and the shortage shortcut uses mint; both retain text
labels so color is not the only cue. This also updates public/login-preview
surfaces through the shared tokens. No authentication is enabled by these changes.

Palette follow-up validation: production build, formatting and 22 desktop/mobile
browser checks passed, including public/login preview, dashboard, both themes and
accessibility checks. The saved previews were refreshed. This does not complete
account signup, verification, login or restaurant authorization.
