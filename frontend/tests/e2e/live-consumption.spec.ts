import { test, expect, type Page } from '@playwright/test';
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

const usage = {
  restaurant_id: 7,
  timezone: 'America/Los_Angeles',
  start_date: '2026-03-11',
  end_date: '2026-03-11',
  calculation_basis: 'current_recipes',
  ingredients: [
    {
      ingredient_id: 3,
      name: 'Rice',
      unit: 'grams',
      estimated_quantity: '9007199254740993.0001',
    },
    {
      ingredient_id: 4,
      name: 'Rice',
      unit: 'bags',
      estimated_quantity: '2.0000',
    },
  ],
};

/**
 * Pick a quick range and apply it. Desktop: "Choose usage dates" popover with
 * "Load usage" (pressed from the keyboard). Phones: "Usage dates" sheet with "Show usage".
 */
async function loadUsage(page: Page, isMobile: boolean, range: string) {
  // "Choose dates" before any range is applied, "Change dates" after.
  await page
    .getByRole('button', { name: /^(Choose|Change) dates$/ })
    .first()
    .click();
  const picker = page.getByRole('dialog', {
    name: isMobile ? 'Usage dates' : 'Choose usage dates',
  });
  await picker
    .getByRole('group', { name: 'Quick ranges' })
    .getByRole('button', { name: range, exact: true })
    .click();
  const apply = picker.getByRole('button', {
    name: isMobile ? 'Show usage' : 'Load usage',
  });
  await apply.focus();
  await page.keyboard.press('Enter');
  await expect(picker).toHaveCount(0);
}

test('live usage supports keyboard submission, exact quantities, context changes and accessible layout', async ({
  page,
  isMobile,
}) => {
  await freezeToday(page);
  const requests: string[] = [];
  await page.route('**/api/v1/restaurants**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/restaurants')) {
      await route.fulfill({ json: restaurants });
      return;
    }
    requests.push(url.pathname + url.search);
    await route.fulfill({ json: usage });
  });
  await page.goto('/inventory/consumption');
  await chooseRestaurant(page, 'River Kitchen');
  // Nothing is read until dates are applied.
  expect(requests).toEqual([]);
  await loadUsage(page, isMobile, 'Today');
  const table = page.getByRole('table', { name: 'Estimated ingredient usage' });
  await expect(
    table.or(page.getByRole('list').filter({ hasText: 'Rice' })).first(),
  ).toBeVisible();
  await expect(page.getByText('9007199254740993.0001').first()).toBeVisible();
  await expect(page.getByText('2.00').first()).toBeVisible();
  await expect(page.getByText('2.0000', { exact: true })).toHaveCount(0);
  // Dev StrictMode may replay one cancelled read; every URL must be the applied range.
  expect(requests.length).toBeGreaterThan(0);
  expect(requests.length).toBeLessThanOrEqual(2);
  expect([...new Set(requests)]).toEqual([
    '/api/v1/restaurants/7/inventory/consumption?start_date=2026-03-11&end_date=2026-03-11',
  ]);
  await expect(
    page.getByText(/does not deduct or change saved stock/),
  ).toBeVisible();
  if (!isMobile) {
    await expect(table.getByRole('rowheader')).toHaveCount(2);
    const scroller = page.getByRole('region', {
      name: 'Estimated ingredient usage table',
    });
    await scroller.focus();
    await expect(scroller).toBeFocused();
    await page.keyboard.press('ArrowRight');
  }
  await expectNoHorizontalOverflow(page);
  await expectNoA11yViolations(page);
  await page.screenshot({
    path: test.info().outputPath('live-consumption.png'),
    fullPage: true,
  });

  // A new range is a new read.
  await loadUsage(page, isMobile, 'Yesterday');
  await expect
    .poll(() => [...new Set(requests)])
    .toContain(
      '/api/v1/restaurants/7/inventory/consumption?start_date=2026-03-10&end_date=2026-03-10',
    );
  // Another restaurant starts from no dates and no results.
  await chooseRestaurant(page, 'Harbor Cafe');
  await expect(page.getByText('9007199254740993.0001')).toHaveCount(0);
  expect(requests.some((r) => r.includes('/restaurants/12/'))).toBe(false);
});

test('usage errors retain inputs and retry into a genuine empty-period state', async ({
  page,
  isMobile,
}) => {
  let fail = true;
  await page.route('**/api/v1/restaurants**', async (route) => {
    if (new URL(route.request().url()).pathname.endsWith('/restaurants')) {
      await route.fulfill({ json: restaurants });
      return;
    }
    await route.fulfill(
      fail
        ? {
            status: 500,
            json: { detail: 'Unable to load ingredient consumption.' },
          }
        : { json: { ...usage, ingredients: [] } },
    );
  });
  await freezeToday(page);
  await page.goto('/inventory/consumption');
  await chooseRestaurant(page, 'River Kitchen');
  await loadUsage(page, isMobile, 'Today');
  await expect(page.getByRole('alert')).toContainText('500');
  await expect(
    page.getByText('No completed-order usage for this period.'),
  ).toHaveCount(0);
  // The failed range stays applied, so Try again re-reads the same dates.
  await expect(
    page.getByRole('button', { name: /^Mar 11/ }).first(),
  ).toBeVisible();
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(
    page.getByText('No completed-order usage for this period.'),
  ).toBeVisible();
  await expect(page.getByRole('table')).toHaveCount(0);
  await page.reload();
  // A reload forgets the selection: no restaurant is pressed.
  await expect(restaurantChoice(page, 'River Kitchen')).toHaveAttribute(
    'aria-pressed',
    'false',
  );
});
