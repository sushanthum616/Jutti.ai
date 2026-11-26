import { test, expect } from '@playwright/test';
import { restaurants } from '../liveFixtures';
import { assessment, waste } from '../reportFixtures';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';
import { chooseRestaurant, freezeToday } from './support/live';

test.use({ timezoneId: 'America/Los_Angeles' });

test('inventory reports: scoped assessment, signed-in history, waste error and retry', async ({
  page,
  isMobile,
}) => {
  await freezeToday(page);
  let fail = true;
  await page.route('**/api/v1/restaurants**', (route) => {
    const url = route.request().url();
    if (url.endsWith('/restaurants'))
      return route.fulfill({ json: restaurants });
    if (url.includes('/12/'))
      return route.fulfill({
        json: { ...assessment, restaurant_id: 12, ingredients: [] },
      });
    if (url.includes('/low-stock')) return route.fulfill({ json: assessment });
    if (url.includes('/waste?')) {
      if (fail)
        return route.fulfill({
          status: 503,
          json: { detail: 'private error' },
        });
      // Default waste range is last week: Mon 2 – Sun 8 March (today is frozen).
      expect(url).toContain('start_date=2026-03-02&end_date=2026-03-08');
      // The app rejects a report whose dates differ from the request, so echo them.
      return route.fulfill({
        json: { ...waste, start_date: '2026-03-02', end_date: '2026-03-08' },
      });
    }
    return route.abort();
  });
  await page.goto('/inventory/reports');
  await chooseRestaurant(page, 'River Kitchen');
  const counts = page.getByRole('region', { name: 'Stock status counts' });
  await expect(
    counts.getByRole('button', { name: /^Low stock 1/ }),
  ).toBeVisible();

  // Desktop: a table row button opens the side inspector; phones: a list row opens a sheet.
  await page
    .getByRole('button', { name: /^Inspect (ingredient #3, )?Rice/ })
    .filter({ visible: true })
    .click();
  const inspector = isMobile
    ? page.getByRole('dialog', { name: 'Rice' })
    : page.getByRole('complementary', { name: 'Ingredient inspector' });
  await expect(
    inspector.getByText(/Movement history needs a signed-in owner/),
  ).toBeVisible();
  await inspector.getByRole('tab', { name: 'Recorded waste' }).click();
  await inspector.getByRole('button', { name: 'Load waste report' }).click();
  // The backend's private detail never reaches the screen.
  await expect(inspector.getByRole('alert')).toContainText('503');
  await expect(inspector.getByRole('alert')).not.toContainText('private');
  fail = false;
  await inspector.getByRole('button', { name: 'Try again' }).click();
  await expect(inspector).toContainText(/0\.50 grams/);
  await expectNoA11yViolations(page);
  await expectNoHorizontalOverflow(page);
  await page.screenshot({
    path: test.info().outputPath('reports.png'),
    fullPage: true,
  });
  if (isMobile) await page.keyboard.press('Escape');

  await chooseRestaurant(page, 'Harbor Cafe');
  await expect(page.getByText(/No ingredients/).first()).toBeVisible();
  await expect(
    page.getByText('Damaged packaging', { exact: true }),
  ).toHaveCount(0);
});
