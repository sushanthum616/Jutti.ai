import { test, expect, type Page } from '@playwright/test';
import { restaurants } from '../liveFixtures';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';
import { chooseRestaurant, freezeToday } from './support/live';

test.use({ timezoneId: 'America/Los_Angeles' });

const SUMMARY = '/dashboard/summary';

/** Serve the restaurant list; record every summary read and answer it with `reply`. */
async function mockBackend(
  page: Page,
  reply: (url: URL) => { status?: number; json: unknown },
): Promise<string[]> {
  const requests: string[] = [];
  await page.route('**/api/v1/restaurants**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/restaurants')) {
      await route.fulfill({ json: restaurants });
      return;
    }
    requests.push(url.pathname + url.search);
    await route.fulfill(reply(url));
  });
  return requests;
}

const summaryFor = (url: URL, orders: number, revenue: string) => ({
  json: {
    restaurant_id: Number(url.pathname.split('/')[4]),
    currency: 'USD',
    timezone: 'America/Los_Angeles',
    start_date: url.searchParams.get('start_date'),
    end_date: url.searchParams.get('end_date'),
    completed_order_count: orders,
    sales_revenue: revenue,
  },
});

/** Unique summary URLs (dev StrictMode may replay one cancelled read). */
const unique = (requests: string[]) => [...new Set(requests)];

test('live dashboard reads only after a restaurant is chosen and keeps a large exact subtotal', async ({
  page,
  isMobile,
}) => {
  await freezeToday(page);
  const requests = await mockBackend(page, (url) =>
    summaryFor(url, 2, '9007199254740993.01'),
  );
  await page.goto('/dashboard/live');
  await expect(
    page.getByRole('region', { name: 'Getting started' }),
  ).toBeVisible();
  expect(requests).toEqual([]);

  await chooseRestaurant(page, 'River Kitchen');
  await expect(
    page.getByText('USD 9007199254740993.01', { exact: true }),
  ).toBeVisible();
  // Default range is "This week": Monday 9 March to (frozen) Wednesday 11 March.
  expect(unique(requests)).toEqual([
    `/api/v1/restaurants/7${SUMMARY}?start_date=2026-03-09&end_date=2026-03-11`,
  ]);
  await expect(
    page.getByRole('article', { name: 'Completed orders' }),
  ).toContainText('2');
  await expect(
    page.getByText('2026-03-09 through 2026-03-11, inclusive', {
      exact: false,
    }),
  ).toBeVisible();
  // Never a sample number on a live page.
  await expect(page.getByText('$29,750', { exact: true })).toHaveCount(0);
  await expectNoHorizontalOverflow(page);
  await expectNoA11yViolations(page);
  await page.screenshot({
    path: test.info().outputPath('live-dashboard.png'),
    fullPage: true,
  });

  if (!isMobile) {
    // A new range is only read once applied.
    await page.getByRole('button', { name: /vs previous period$/ }).click();
    const picker = page.getByRole('dialog', { name: 'Choose sales dates' });
    await picker.getByRole('button', { name: 'Today' }).click();
    expect(unique(requests)).toHaveLength(1);
    await picker.getByRole('button', { name: 'Show sales' }).click();
    await expect
      .poll(() => unique(requests))
      .toContain(
        `/api/v1/restaurants/7${SUMMARY}?start_date=2026-03-11&end_date=2026-03-11`,
      );
  }

  // Switching restaurant re-reads the summary for the new restaurant only.
  await chooseRestaurant(page, 'Harbor Cafe');
  await expect
    .poll(() => unique(requests).filter((r) => r.includes('/restaurants/12/')))
    .toHaveLength(1);
});

test('live summary error is distinct from an actual zero-sales response', async ({
  page,
}) => {
  await freezeToday(page);
  let fail = true;
  await mockBackend(page, (url) =>
    fail
      ? { status: 500, json: { detail: 'Unable to load dashboard summary.' } }
      : summaryFor(url, 0, '0.00'),
  );
  await page.goto('/dashboard/live');
  await chooseRestaurant(page, 'River Kitchen');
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
