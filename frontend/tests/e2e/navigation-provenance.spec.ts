import { test, expect } from '@playwright/test';

test('demo shortcuts keep their sample source and do not request backend records', async ({
  page,
}) => {
  const apiRequests: string[] = [];
  await page.route('**/api/v1/**', async (route) => {
    apiRequests.push(route.request().url());
    await route.fulfill({ json: [] });
  });
  await page.goto('/dashboard/demo');
  await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
  const banner = page.locator('.workspace-banner');
  await expect(banner.locator('.workspace-banner-action')).toHaveAttribute(
    'href',
    '/orders',
  );
  const inventory = banner.getByRole('link', { name: /^Inventory demo/ });
  await expect(inventory).toHaveAttribute('href', '/inventory');
  await inventory.click();
  await expect(page).toHaveURL(/\/inventory$/);
  await expect(page.getByText('Mozzarella', { exact: true })).toBeVisible();
  expect(apiRequests).toEqual([]);
});

test('preview disclosure and search agree without removing direct routes', async ({
  page,
  isMobile,
}) => {
  await page.route('**/api/v1/restaurants**', async (route) =>
    route.fulfill({ json: [] }),
  );
  await page.goto('/dashboard/demo');
  await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
  if (isMobile)
    await page.getByRole('button', { name: 'Open navigation' }).click();
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  const previews = navigation.locator('details');
  await expect(previews).not.toHaveAttribute('open');
  const orders = navigation.getByRole('link', {
    name: 'Saved orders preview',
    exact: true,
  });
  await expect(orders).not.toBeVisible();
  await previews.locator('summary').click();
  await expect(orders).toHaveAttribute('href', '/orders/live');
  await expect(orders).toBeVisible();
  await expect(
    navigation.getByText(
      'Requires a compatible development backend. Not served by the authenticated read pilot.',
      { exact: true },
    ),
  ).toBeVisible();
  if (isMobile) await page.keyboard.press('Escape');
  await page
    .getByRole('button', { name: 'Search workspace', exact: true })
    .click();
  const palette = page.getByRole('dialog', { name: 'Find your way' });
  await palette
    .getByRole('textbox', { name: 'Search pages' })
    .fill('Saved orders');
  await palette
    .getByRole('button', { name: 'Saved orders preview', exact: true })
    .click();
  await expect(page).toHaveURL(/\/orders\/live$/);
  await expect(
    page.getByText('Integration preview · Compatible backend required', {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page
      .getByRole('main')
      .getByText(
        'Requires a compatible development backend. Not served by the authenticated read pilot.',
        { exact: true },
      ),
  ).toBeVisible();
});

test('public feature shortcuts describe demos and retain the intended destinations', async ({
  page,
}) => {
  await page.goto('/');
  const features = page.locator('#what-we-do');
  await expect(
    features.getByRole('link', { name: 'Orders demo', exact: true }),
  ).toHaveAttribute('href', '/orders');
  await expect(
    features.getByRole('link', { name: 'Assistant demo', exact: true }),
  ).toHaveAttribute('href', '/assistant');
  await expect(
    features.getByRole('link', { name: 'Inventory demo', exact: true }),
  ).toHaveCount(1);
  await expect(
    features.getByRole('link', { name: 'Explore inventory demo', exact: true }),
  ).toHaveAttribute('href', '/inventory');
  await expect(features).toContainText('separate from your restaurant account');
  await features
    .getByRole('link', { name: 'Orders demo', exact: true })
    .click();
  await expect(page).toHaveURL(/\/orders$/);
  await expect(
    page.getByRole('heading', { name: 'A clear view of every service.' }),
  ).toBeVisible();
});
