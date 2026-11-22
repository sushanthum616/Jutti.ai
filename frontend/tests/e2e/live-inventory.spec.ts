import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { restaurants, ingredients, balances } from '../liveFixtures';

test('live inventory uses scoped records, preserves missing data and works by keyboard', async ({
  page,
}) => {
  await page.route('**/api/v1/restaurants**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    const body = path.endsWith('/restaurants')
      ? restaurants
      : path.endsWith('/7/ingredients')
        ? ingredients
        : path.endsWith('/7/inventory')
          ? balances
          : [];
    await route.fulfill({ json: body });
  });
  await page.goto('/inventory/live');
  await expect(
    page.getByText('Integration preview · Compatible backend required', {
      exact: true,
    }),
  ).toBeVisible();
  const picker = page.getByRole('combobox', { name: 'Restaurant' });
  await picker.selectOption('7');
  await expect(page.getByText('99999999.9999', { exact: true })).toBeVisible();
  await expect(page.getByText('0.00', { exact: true })).toBeVisible();
  await expect(page.getByText('2.50', { exact: true })).toBeVisible();
  await expect(page.getByText('2.5000', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('row', { name: /Tomato/ })).toContainText(
    'Not recorded',
  );
  await expect(page.getByRole('alert')).toContainText(
    'no matching ingredient details',
  );
  await expect(page.getByText('Inactive', { exact: true })).toBeVisible();
  await expect(page.getByText('Mozzarella', { exact: true })).toHaveCount(0);
  const search = page.getByRole('textbox', { name: 'Search live ingredients' });
  await search.focus();
  await page.keyboard.type('Tomato');
  await expect(page.getByText('99999999.9999', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Clear search' }).click();
  await expect(page.getByText('99999999.9999', { exact: true })).toBeVisible();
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
    path: test.info().outputPath('live-inventory.png'),
    fullPage: true,
  });
  await picker.selectOption('12');
  await expect(page.getByText('No inventory records')).toBeVisible();
  await expect(page.getByText('99999999.9999', { exact: true })).toHaveCount(0);
});

test('failed live read offers retry without fixture fallback', async ({
  page,
}) => {
  let fail = true;
  await page.route('**/api/v1/restaurants**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/ingredients') && fail) {
      await route.fulfill({
        status: 500,
        json: { detail: 'Unable to list ingredients.' },
      });
      return;
    }
    await route.fulfill({
      json: path.endsWith('/restaurants')
        ? restaurants
        : path.endsWith('/ingredients')
          ? ingredients
          : balances,
    });
  });
  await page.goto('/inventory/live');
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  await expect(page.getByRole('alert')).toContainText('500');
  await expect(page.getByText('No inventory records')).toHaveCount(0);
  await expect(page.getByText('99999999.9999', { exact: true })).toHaveCount(0);
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('99999999.9999', { exact: true })).toBeVisible();
});
