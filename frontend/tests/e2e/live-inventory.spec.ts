import { test, expect, type Page } from '@playwright/test';
import { restaurants, ingredients, balances } from '../liveFixtures';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';
import { chooseRestaurant } from './support/live';

/** Desktop renders an "Ingredients" table, phones an "Ingredients" list. */
const ingredientView = (page: Page) =>
  page
    .getByRole('table', { name: 'Ingredients' })
    .or(page.getByRole('list', { name: 'Ingredients' }))
    .filter({ visible: true });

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
  await chooseRestaurant(page, 'River Kitchen');
  const view = ingredientView(page);
  // Exact saved quantities in their recorded unit; trailing zeros trimmed to 2 places.
  await expect(view).toContainText('99999999.9999 grams');
  await expect(view).toContainText('0.00 bags');
  await expect(view).toContainText('2.50');
  await expect(view).not.toContainText('2.5000');
  // A missing balance is "Not recorded", never zero.
  await expect(view).toContainText(/Tomato.*Not recorded/);
  await expect(page.getByRole('alert')).toContainText(
    'no matching ingredient details',
  );
  await expect(view).toContainText('Inactive');
  // No sample ingredients on a live page.
  await expect(page.getByText('Mozzarella')).toHaveCount(0);

  const search = page.getByRole('searchbox', {
    name: 'Search name or ingredient ID',
  });
  await search.focus();
  await page.keyboard.type('Tomato');
  await expect(view).not.toContainText('99999999.9999');
  await search.fill('');
  await expect(view).toContainText('99999999.9999 grams');
  await expectNoHorizontalOverflow(page);
  await expectNoA11yViolations(page);
  await page.screenshot({
    path: test.info().outputPath('live-inventory.png'),
    fullPage: true,
  });

  await chooseRestaurant(page, 'Harbor Cafe');
  await expect(page.getByText('No inventory records yet')).toBeVisible();
  await expect(page.getByText(/99999999\.9999/)).toHaveCount(0);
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
  await chooseRestaurant(page, 'River Kitchen');
  await expect(page.getByRole('alert')).toContainText('500');
  await expect(page.getByText('No inventory records yet')).toHaveCount(0);
  await expect(page.getByText(/99999999\.9999/)).toHaveCount(0);
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(ingredientView(page)).toContainText('99999999.9999 grams');
});
