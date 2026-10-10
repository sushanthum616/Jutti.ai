import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
test('dashboard period, chart control, and CSV export', async ({ page }) => {
  await page.goto('/dashboard/demo');
  await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
  await page.getByLabel('Reporting period').selectOption('30d');
  await expect(
    page.getByText('Aug 24 – Sep 22, 2026', { exact: true }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Orders', exact: true }).click();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export report' }).click();
  expect((await download).suggestedFilename()).toBe('restropilot-overview.csv');
});
test('inventory search, stock details, and no horizontal page overflow', async ({
  page,
}) => {
  await page.goto('/inventory');
  await expect(page.getByText('Mozzarella', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Needs attention' }).click();
  await expect(page.getByText('Beef patties', { exact: true })).toHaveCount(0);
  await page
    .getByRole('button', { name: 'View Mozzarella', exact: true })
    .click();
  await expect(page.getByRole('dialog')).toContainText('Valley Dairy Co.');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByLabel('Search ingredients').fill('not-an-ingredient');
  await expect(page.getByText('No ingredients found')).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});
test('assistant evidence and explicit approval', async ({ page }) => {
  await page.goto('/assistant');
  await page.getByRole('button', { name: /Check your stock/ }).click();
  await expect(page.getByText('8 kg on hand', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('button', { name: 'Confirm decision' }).click();
  await expect(page.getByText('approved', { exact: true })).toBeVisible();
  await expect(
    page.getByText('Demo decision recorded. No purchase was placed.', {
      exact: true,
    }),
  ).toBeVisible();
});
test('keyboard workspace search and accessible menu', async ({
  page,
  isMobile,
}) => {
  await page.goto('/dashboard/demo');
  await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
  if (isMobile) {
    await page.getByRole('button', { name: 'Open navigation' }).click();
    await page
      .getByRole('link', { name: 'Menu performance', exact: true })
      .click();
  } else {
    await page.getByRole('button', { name: /Search workspace/ }).click();
    await page.getByRole('textbox', { name: 'Search pages' }).fill('menu');
    await page
      .getByRole('button', { name: 'Menu performance', exact: true })
      .click();
  }
  await expect(
    page.getByRole('heading', { name: 'Find the stars on your menu.' }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Salads', exact: true }).click();
  await expect(page.getByText('Caesar Salad', { exact: true })).toBeVisible();
  await expect(page.getByText('Margherita Pizza', { exact: true })).toHaveCount(
    0,
  );
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .analyze();
  expect(results.violations).toEqual([]);
});
test('screens load at the target viewport', async ({ page }) => {
  for (const path of [
    '/dashboard/demo',
    '/orders',
    '/inventory',
    '/finance',
    '/forecast',
    '/menu',
    '/assistant',
    '/connection',
  ]) {
    await page.goto(path);
    await expect(page.locator('h1')).toBeVisible();
    await expect(
      page.getByRole('status', { name: 'Loading data' }),
    ).toHaveCount(0);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
  }
});
