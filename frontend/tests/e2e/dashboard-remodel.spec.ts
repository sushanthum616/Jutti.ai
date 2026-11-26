import { test, expect } from '@playwright/test';
import { restaurants } from '../liveFixtures';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';
import {
  chooseRestaurant,
  freezeToday,
  restaurantChoice,
} from './support/live';

test.use({ timezoneId: 'America/Los_Angeles' });

test('live dashboard: start state, recorded totals, responsive layout and kept restaurant', async ({
  page,
}) => {
  test.setTimeout(90_000);
  await freezeToday(page);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.route('**/api/v1/restaurants**', (route) => {
    const url = new URL(route.request().url());
    return route.fulfill({
      json: url.pathname.endsWith('/restaurants')
        ? restaurants
        : {
            restaurant_id: 7,
            currency: 'USD',
            timezone: 'America/Los_Angeles',
            start_date: url.searchParams.get('start_date'),
            end_date: url.searchParams.get('end_date'),
            completed_order_count: 1,
            sales_revenue: '27.00',
          },
    });
  });
  await page.goto('/dashboard/live');
  await expect(
    page.getByRole('heading', {
      name: 'One restaurant. A shared view of the facts.',
    }),
  ).toBeVisible();
  await chooseRestaurant(page, 'River Kitchen');
  await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();
  await expect(
    page.getByRole('heading', { level: 1, name: /1 completed order/ }),
  ).toBeVisible();
  // The backend has totals only, so the chart explains that and links to live orders.
  await expect(
    page.getByRole('link', { name: 'Explore live orders' }),
  ).toHaveAttribute('href', '/orders/live');

  for (const width of [375, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();
    await expectNoHorizontalOverflow(page);
    await expectNoA11yViolations(page);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({
      path: test.info().outputPath(`dashboard-${width}.png`),
      fullPage: true,
    });
  }

  // The chosen restaurant carries over to the other live pages.
  await page
    .getByRole('navigation', { name: 'Main' })
    .getByRole('link', { name: 'Inventory', exact: true })
    .click();
  await expect(page).toHaveURL(/\/inventory\/live$/);
  await expect(restaurantChoice(page, 'River Kitchen')).toHaveAttribute(
    'aria-pressed',
    'true',
  );
});
