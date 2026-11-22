import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { restaurants } from '../liveFixtures';

const usage = {
  restaurant_id: 7,
  timezone: 'America/Los_Angeles',
  start_date: '2026-01-15',
  end_date: '2026-01-15',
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
test('live usage supports keyboard submission, exact quantities, context changes and accessible layout', async ({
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
    await route.fulfill({ json: usage });
  });
  await page.goto('/inventory/consumption');
  await expect(
    page.getByText('Integration preview · Compatible backend required', {
      exact: true,
    }),
  ).toBeVisible();
  const selector = page.getByRole('combobox', { name: 'Restaurant' });
  await selector.selectOption('7');
  await page.getByLabel('Start date').fill('2026-01-15');
  await page.getByLabel('End date').fill('2026-01-15');
  expect(requests).toEqual([]);
  await page.getByRole('button', { name: 'Load usage' }).focus();
  await page.keyboard.press('Enter');
  await expect(
    page.getByText('9007199254740993.0001', { exact: true }),
  ).toBeVisible();
  await expect(page.getByText('2.00', { exact: true })).toBeVisible();
  await expect(page.getByText('2.0000', { exact: true })).toHaveCount(0);
  expect(requests.length).toBeGreaterThan(0);
  expect(requests.length).toBeLessThanOrEqual(2); // Development Strict Mode replay.
  expect([...new Set(requests)]).toEqual([
    '/api/v1/restaurants/7/inventory/consumption?start_date=2026-01-15&end_date=2026-01-15',
  ]);
  await expect(page.getByRole('rowheader')).toHaveCount(2);
  await expect(
    page.getByText(/does not deduct or change saved stock/),
  ).toBeVisible();
  const table = page.getByRole('region', {
    name: 'Estimated ingredient usage table',
  });
  await table.focus();
  await expect(table).toBeFocused();
  await page.keyboard.press('ArrowRight');
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  expect(
    (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze())
      .violations,
  ).toEqual([]);
  await page.screenshot({
    path: test.info().outputPath('live-consumption.png'),
    fullPage: true,
  });
  await page.getByLabel('End date').fill('2026-01-16');
  await expect(page.getByRole('table')).toHaveCount(0);
  await selector.selectOption('12');
  await expect(page.getByLabel('Start date')).toHaveValue('');
  await expect(page.getByLabel('End date')).toHaveValue('');
});

test('usage errors retain inputs and retry into a genuine empty-period state', async ({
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
        ? {
            status: 500,
            json: { detail: 'Unable to load ingredient consumption.' },
          }
        : { json: { ...usage, ingredients: [] } },
    );
  });
  await page.goto('/inventory/consumption');
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  await page.getByLabel('Start date').fill('2026-01-15');
  await page.getByLabel('End date').fill('2026-01-15');
  await page.getByRole('button', { name: 'Load usage' }).click();
  await expect(page.getByRole('alert')).toContainText('500');
  await expect(
    page.getByText('No completed-order usage for this period.'),
  ).toHaveCount(0);
  await expect(page.getByLabel('Start date')).toHaveValue('2026-01-15');
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(
    page.getByText('No completed-order usage for this period.'),
  ).toBeVisible();
  await expect(page.getByRole('table')).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('combobox', { name: 'Restaurant' })).toHaveValue(
    '',
  );
});
