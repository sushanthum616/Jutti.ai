import { test, expect } from '@playwright/test';
import { restaurants } from '../liveFixtures';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';
import { chooseRestaurant, restaurantChoice } from './support/live';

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

test('live orders read lines only on request, keep captured prices and work by keyboard', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const requests: string[] = [];
  await page.route('**/api/v1/restaurants**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    requests.push(path);
    // Live pages are read-only.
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
  await chooseRestaurant(page, 'River Kitchen');
  const view = page.getByRole('button', { name: 'View order #41' });
  await expect(view).toBeVisible();
  // Item lines are read only when an order is opened.
  expect(requests.some((path) => path.endsWith('/items'))).toBe(false);
  await view.focus();
  await page.keyboard.press('Enter');
  const detail = page.getByRole('dialog', { name: '#41' });
  await expect(detail).toBeVisible();
  // Each line keeps its captured sale price exactly.
  await expect(
    detail.getByRole('cell', { name: 'USD 11.50', exact: true }),
  ).toHaveCount(2);
  await expect(
    detail.getByRole('cell', { name: /^Item #3 Line #5[12]$/ }),
  ).toHaveCount(2);
  await expectNoHorizontalOverflow(page);
  await expectNoA11yViolations(page);
  await page.screenshot({
    path: test.info().outputPath('live-orders.png'),
    fullPage: true,
  });
  await page.keyboard.press('Escape');
  await expect(detail).toHaveCount(0);

  await chooseRestaurant(page, 'Harbor Cafe');
  await expect(page.getByText('No saved orders yet')).toBeVisible();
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
  await chooseRestaurant(page, 'River Kitchen');
  await page.getByRole('button', { name: 'View order #41' }).click();
  const detail = page.getByRole('dialog', { name: '#41' });
  await expect(detail.getByRole('alert')).toContainText('500');
  await expect(detail.getByText('No saved items', { exact: true })).toHaveCount(
    0,
  );
  fail = false;
  await detail.getByRole('button', { name: 'Try again' }).click();
  await expect(
    detail.getByText('No saved items', { exact: true }),
  ).toBeVisible();
  await page.keyboard.press('Escape');
  await page.reload();
  // A reload forgets the selection: no restaurant is pressed.
  await expect(restaurantChoice(page, 'River Kitchen')).toHaveAttribute(
    'aria-pressed',
    'false',
  );
});
