import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { restaurants } from '../liveFixtures';
import { menus, preview } from '../shortageFixtures';

test('manual shortage plan preserves exact stock states and supports keyboard and mobile layouts', async ({
  page,
}) => {
  const requests: { method: string; url: string; body: unknown }[] = [];
  await page.route('**/api/v1/restaurants**', async (route) => {
    const request = route.request();
    if (request.url().endsWith('/restaurants'))
      return route.fulfill({ json: restaurants });
    if (request.url().endsWith('/menu-items'))
      return route.fulfill({
        json: request.url().includes('/7/') ? menus : [],
      });
    requests.push({
      method: request.method(),
      url: request.url(),
      body: request.postDataJSON(),
    });
    await route.fulfill({ json: preview });
  });
  await page.goto('/inventory/shortages');
  await expect(
    page.getByText('Integration preview · Compatible backend required', {
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  await page.getByRole('combobox', { name: 'Menu item' }).selectOption('2');
  await page.getByRole('button', { name: 'Add item' }).click();
  await page.getByLabel('Whole quantity for menu 2').fill('60');
  expect(requests).toEqual([]);
  await page.getByRole('button', { name: 'Preview shortages' }).focus();
  await page.keyboard.press('Enter');
  const table = page.getByRole('table');
  await expect(table).toBeVisible();
  await expect(
    table.getByText('9007199254740993.0001', { exact: true }),
  ).toHaveCount(2);
  await expect(table.getByText('Unknown', { exact: true })).toHaveCount(2);
  await expect(table.getByText('Stock unknown', { exact: true })).toBeVisible();
  await expect(table.getByText('0.00', { exact: true })).toHaveCount(2);
  await expect(page.getByText('Rice side (#2): 60 whole units')).toBeVisible();
  expect(requests.length).toBeGreaterThan(0);
  expect(requests.length).toBeLessThanOrEqual(2);
  expect(
    requests.every(
      (request) =>
        request.method === 'POST' &&
        request.url.endsWith('/restaurants/7/inventory/shortages/preview'),
    ),
  ).toBe(true);
  for (const request of requests)
    expect(request.body).toEqual({ items: preview.items });
  expect(
    (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze())
      .violations,
  ).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: test.info().outputPath('live-shortage.png'),
    fullPage: true,
  });
  await page
    .getByRole('region', { name: 'Ingredient shortage results' })
    .focus();
  await page.keyboard.press('ArrowRight');
  await page.getByLabel('Whole quantity for menu 2').fill('61');
  await expect(table).toHaveCount(0);
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('12');
  await expect(page.getByText('No menu items yet')).toBeVisible();
  await expect(page.getByLabel('Whole quantity for menu 2')).toHaveCount(0);
});

test('failed preview keeps the manual plan and recovers by explicit retry', async ({
  page,
}) => {
  let fail = true;
  await page.route('**/api/v1/restaurants**', async (route) => {
    if (route.request().url().endsWith('/restaurants'))
      return route.fulfill({ json: restaurants });
    if (route.request().url().endsWith('/menu-items'))
      return route.fulfill({ json: menus });
    await route.fulfill(
      fail
        ? {
            status: 500,
            json: { detail: 'Unable to calculate inventory shortages.' },
          }
        : { json: preview },
    );
  });
  await page.goto('/inventory/shortages');
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  await page.getByRole('combobox', { name: 'Menu item' }).selectOption('2');
  await page.getByRole('button', { name: 'Add item' }).click();
  await page.getByLabel('Whole quantity for menu 2').fill('60');
  await page.getByRole('button', { name: 'Preview shortages' }).click();
  await expect(page.getByRole('alert')).toContainText('500');
  await expect(page.getByRole('table')).toHaveCount(0);
  await expect(page.getByLabel('Whole quantity for menu 2')).toHaveValue('60');
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('table')).toBeVisible();
  await page.reload();
  await expect(page.getByRole('combobox', { name: 'Restaurant' })).toHaveValue(
    '',
  );
});
