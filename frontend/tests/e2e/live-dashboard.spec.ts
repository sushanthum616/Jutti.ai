import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { restaurants } from '../liveFixtures';

test('live dashboard requests explicit local dates and preserves a large exact subtotal', async ({
  page,
}) => {
  const requests: string[] = [];
  await page.route('**/api/v1/restaurants**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/restaurants')) {
      await route.fulfill({ json: restaurants });
      return;
    }
    requests.push(url.pathname + url.search);
    await route.fulfill({
      json: {
        restaurant_id: 7,
        currency: 'USD',
        timezone: 'America/Los_Angeles',
        start_date: url.searchParams.get('start_date'),
        end_date: url.searchParams.get('end_date'),
        completed_order_count: 2,
        sales_revenue: '9007199254740993.01',
      },
    });
  });
  await page.goto('/dashboard/live');
  await expect(
    page.getByText('Integration preview · Compatible backend required', {
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  await page.getByLabel('Start date').fill('2026-03-08');
  await page.getByLabel('End date').fill('2026-03-08');
  expect(requests).toEqual([]);
  await page.getByRole('button', { name: 'Load summary' }).click();
  await expect(
    page.getByText('USD 9007199254740993.01', { exact: true }),
  ).toBeVisible();
  // Development StrictMode replays effect setup; the cancelled read may still
  // reach interception. Check every URL while allowing that single replay.
  expect(requests.length).toBeGreaterThanOrEqual(1);
  expect(requests.length).toBeLessThanOrEqual(2);
  expect([...new Set(requests)]).toEqual([
    '/api/v1/restaurants/7/dashboard/summary?start_date=2026-03-08&end_date=2026-03-08',
  ]);
  await expect(
    page.getByRole('article', { name: 'Completed orders' }),
  ).toContainText('2');
  await expect(page.getByText('$29,750', { exact: true })).toHaveCount(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .analyze();
  expect(results.violations).toEqual([]);
  await page.screenshot({
    path: test.info().outputPath('live-dashboard.png'),
    fullPage: true,
  });
  await page.getByLabel('End date').fill('2026-03-09');
  await expect(
    page.getByText('USD 9007199254740993.01', { exact: true }),
  ).toHaveCount(0);
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('12');
  await expect(page.getByLabel('Start date')).toHaveValue('');
});

test('live summary error is distinct from an actual zero-sales response', async ({
  page,
}) => {
  let fail = true;
  await page.route('**/api/v1/restaurants**', async (route) => {
    if (new URL(route.request().url()).pathname.endsWith('/restaurants')) {
      await route.fulfill({ json: restaurants });
      return;
    }
    await route.fulfill(
      fail
        ? { status: 500, json: { detail: 'Unable to load dashboard summary.' } }
        : {
            json: {
              restaurant_id: 7,
              currency: 'USD',
              timezone: 'America/Los_Angeles',
              start_date: '2026-01-15',
              end_date: '2026-01-15',
              completed_order_count: 0,
              sales_revenue: '0.00',
            },
          },
    );
  });
  await page.goto('/dashboard/live');
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  await page.getByLabel('Start date').fill('2026-01-15');
  await page.getByLabel('End date').fill('2026-01-15');
  await page.getByRole('button', { name: 'Load summary' }).click();
  await expect(page.getByRole('alert')).toContainText('500');
  await expect(
    page.getByText('No completed sales recorded for this period.'),
  ).toHaveCount(0);
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(
    page.getByText('No completed sales recorded for this period.'),
  ).toBeVisible();
  await expect(page.getByText('USD 0.00', { exact: true })).toBeVisible();
});
