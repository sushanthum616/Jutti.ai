import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { restaurants } from '../liveFixtures';

const orders = [
  {
    id: 41,
    restaurant_id: 7,
    status: 'completed',
    created_at: '2026-01-15T00:30:00Z',
    completed_at: '2026-01-15T01:00:00Z',
    recorded_by_user_id: null,
  },
];
const items = [51, 52].map((id) => ({
  id,
  restaurant_id: 7,
  order_id: 41,
  menu_item_id: 3,
  quantity: 2,
  sale_price: '11.50',
}));

test('live orders preserve captured lines, support keyboard selection and fit both themes', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const requests: string[] = [];
  await page.route('**/api/v1/restaurants**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    requests.push(path);
    expect(route.request().method()).toBe('GET');
    await route.fulfill({
      json: path.endsWith('/restaurants')
        ? restaurants
        : path.endsWith('/7/orders')
          ? orders
          : path.endsWith('/41/items')
            ? items
            : [],
    });
  });
  await page.goto('/orders/live');
  await expect(
    page.getByText('Integration preview · Compatible backend required', {
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  const select = page.getByRole('button', { name: 'View order #41' });
  await expect(select).toBeVisible();
  expect(requests.some((path) => path.endsWith('/items'))).toBe(false);
  await select.focus();
  await page.keyboard.press('Enter');
  await expect(select).toHaveAttribute('aria-pressed', 'true');
  const detail = page.getByRole('region', { name: 'Order items' });
  await expect(detail.getByText('USD 11.50', { exact: true })).toHaveCount(2);
  await expect(detail.getByText('#3', { exact: true })).toHaveCount(2);
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator('html')).toHaveAttribute(
      'data-theme',
      colorScheme,
    );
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
      path: test.info().outputPath(`live-orders-${colorScheme}.png`),
      fullPage: true,
    });
  }
  await page.getByRole('button', { name: 'Refresh orders' }).click();
  await expect(detail).toHaveCount(0);
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('12');
  await expect(
    page.getByText('No saved orders', { exact: true }),
  ).toBeVisible();
  await expect(page.getByText('USD 11.50', { exact: true })).toHaveCount(0);
});

test('order item failure retries into empty success without demo fallback', async ({
  page,
}) => {
  let fail = true;
  await page.route('**/api/v1/restaurants**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/items') && fail)
      return route.fulfill({
        status: 500,
        json: { detail: 'Unable to list order items.' },
      });
    await route.fulfill({
      json: path.endsWith('/restaurants')
        ? restaurants
        : path.endsWith('/orders')
          ? orders
          : [],
    });
  });
  await page.goto('/orders/live');
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  await page.getByRole('button', { name: 'View order #41' }).click();
  await expect(page.getByRole('alert')).toContainText('500');
  await expect(page.getByText('No saved items', { exact: true })).toHaveCount(
    0,
  );
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('No saved items', { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('combobox', { name: 'Restaurant' })).toHaveValue(
    '',
  );
});
