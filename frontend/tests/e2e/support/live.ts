import type { Page } from '@playwright/test';

/**
 * Live pages pick a restaurant from a "Restaurant" group: segmented buttons on desktop,
 * a scrolling pill row on phones. Both are in the DOM, so take the visible one.
 */
export function restaurantChoice(page: Page, name: string) {
  // Orders' phone pills are labelled "Restaurant: <name>"; elsewhere just "<name>".
  const label = new RegExp(
    `^(Restaurant: )?${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`,
  );
  return page
    .getByRole('group', { name: 'Restaurant', exact: true })
    .filter({ visible: true })
    .getByRole('button', { name: label });
}

export async function chooseRestaurant(page: Page, name: string) {
  await restaurantChoice(page, name).click();
}

/**
 * Freeze "today" so date presets are deterministic. Wednesday 11 March 2026, noon in
 * Los Angeles: "This week" (the live dashboard default) is 2026-03-09 → 2026-03-11.
 * Pair with `test.use({ timezoneId: 'America/Los_Angeles' })`.
 */
export const FIXED_NOW = new Date('2026-03-11T12:00:00-07:00');

export async function freezeToday(page: Page) {
  await page.clock.setFixedTime(FIXED_NOW);
}
