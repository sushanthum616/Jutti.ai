import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { restaurants } from '../liveFixtures';

test('theme follows the system and preserves an explicit choice across reloads', async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto('/dashboard/demo');
  const root = page.locator('html');
  const theme = page.getByRole('combobox', { name: 'Color theme' });
  await expect(theme).toHaveValue('system');
  await expect(root).toHaveAttribute('data-theme', 'dark');
  await page.emulateMedia({ colorScheme: 'light' });
  await expect(root).toHaveAttribute('data-theme', 'light');
  await theme.selectOption('dark');
  await page.reload();
  await expect(theme).toHaveValue('dark');
  await expect(root).toHaveAttribute('data-theme', 'dark');
  await theme.selectOption('light');
  await page.emulateMedia({ colorScheme: 'dark' });
  await expect(root).toHaveAttribute('data-theme', 'light');
  await theme.selectOption('system');
  await expect(root).toHaveAttribute('data-theme', 'dark');
});

test('theme selection still works when browser storage is blocked', async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', {
      get() {
        throw new DOMException('Blocked', 'SecurityError');
      },
    });
  });
  await page.goto('/dashboard/demo');
  await page
    .getByRole('combobox', { name: 'Color theme' })
    .selectOption('dark');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
});

test('tablet navigation keeps the workspace inert, closes with Escape and survives desktop resize', async ({
  page,
}) => {
  await page.setViewportSize({ width: 820, height: 1180 });
  await page.goto('/dashboard/demo');
  const opener = page.getByRole('button', { name: 'Open navigation' });
  await opener.click();
  const drawer = page.getByRole('dialog', { name: 'Navigation', exact: true });
  await expect(drawer).toBeVisible();
  await drawer.getByRole('button', { name: 'Close dialog' }).focus();
  await page.keyboard.press('Tab');
  expect(
    await drawer.evaluate((node) => node.contains(document.activeElement)),
  ).toBe(true);
  await page
    .getByRole('combobox', { name: 'Color theme' })
    .evaluate((node) => (node as HTMLElement).focus());
  expect(
    await drawer.evaluate((node) => node.contains(document.activeElement)),
  ).toBe(true);
  await page.keyboard.press('Escape');
  await expect(drawer).toHaveCount(0);
  await expect(opener).toBeFocused();
  await opener.click();
  await drawer
    .getByRole('link', { name: 'Menu performance', exact: true })
    .click();
  await expect(page).toHaveURL(/\/menu$/);
  await expect(drawer).toHaveCount(0);
  await opener.click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await expect(drawer).toHaveCount(0);
  await expect(
    page.getByRole('navigation', { name: 'Main navigation' }),
  ).toBeVisible();
  expect(await page.evaluate(() => document.body.style.overflow)).not.toBe(
    'hidden',
  );
});

for (const theme of ['light', 'dark'] as const) {
  test(`${theme} screens remain accessible and fit narrow phones and tablets`, async ({
    page,
  }) => {
    test.setTimeout(120_000);
    await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
    for (const width of [320, 820]) {
      await page.setViewportSize({ width, height: 1000 });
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
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
          `${path} at ${width}px`,
        ).toBe(true);
        if (width === 320) {
          const result = await new AxeBuilder({ page })
            .withTags(['wcag2a', 'wcag2aa'])
            .analyze();
          expect(result.violations, `${path} in ${theme}`).toEqual([]);
        }
      }
    }
  });
}

test('live summary forms and exact amounts stay readable in both themes', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.route('**/api/v1/restaurants**', async (route) => {
    const url = new URL(route.request().url());
    await route.fulfill({
      json: url.pathname.endsWith('/restaurants')
        ? restaurants
        : {
            restaurant_id: 7,
            currency: 'USD',
            timezone: 'America/Los_Angeles',
            start_date: '2026-03-08',
            end_date: '2026-03-08',
            completed_order_count: 42,
            sales_revenue: '9007199254740993.01',
          },
    });
  });
  await page.goto('/dashboard/live');
  await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
  await page.getByLabel('Start date').fill('2026-03-08');
  await page.getByLabel('End date').fill('2026-03-08');
  await page.getByRole('button', { name: 'Load summary' }).click();
  for (const theme of ['light', 'dark']) {
    await page
      .getByRole('combobox', { name: 'Color theme' })
      .selectOption(theme);
    await expect(
      page.getByText('USD 9007199254740993.01', { exact: true }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    const result = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa'])
      .analyze();
    expect(result.violations).toEqual([]);
  }
});
