import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { restaurants } from '../liveFixtures';

for (const theme of ['light', 'dark'] as const) {
  test(`dashboard remodel: ${theme} hierarchy, tools and responsive reporting`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
    await page.route('**/api/v1/restaurants**', (route) =>
      route.fulfill({
        json: route.request().url().endsWith('/restaurants')
          ? restaurants
          : {
              restaurant_id: 7,
              currency: 'USD',
              timezone: 'America/Los_Angeles',
              start_date: '2026-01-15',
              end_date: '2026-01-15',
              completed_order_count: 1,
              sales_revenue: '27.00',
            },
      }),
    );
    await page.goto('/dashboard/live');
    await expect(
      page.getByRole('heading', {
        name: 'One restaurant. A shared view of the facts.',
      }),
    ).toBeVisible();
    await expect(page.getByLabel('Start date')).toHaveCount(0);
    await page.getByRole('combobox', { name: 'Restaurant' }).selectOption('7');
    await expect(
      page.getByRole('heading', { name: 'Your records, in focus.' }),
    ).toBeVisible();
    await page.getByLabel('Start date').fill('2026-01-15');
    await page.getByLabel('End date').fill('2026-01-15');
    await page.getByRole('button', { name: 'Load summary' }).click();
    await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();
    await expect(
      page.getByRole('link', { name: 'Explore live orders' }),
    ).toHaveAttribute('href', '/orders/live');
    const tools = page.getByRole('region', {
      name: 'Continue with inventory.',
    });
    await expect(tools.getByRole('link')).toHaveCount(3);
    for (const width of [375, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: 1000 });
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      expect(
        (
          await new AxeBuilder({ page })
            .withTags(['wcag2a', 'wcag2aa'])
            .analyze()
        ).violations,
      ).toEqual([]);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({
        path: test.info().outputPath(`dashboard-${theme}-${width}.png`),
        fullPage: true,
      });
    }
    await tools.getByRole('link', { name: /Saved inventory/ }).click();
    await expect(page).toHaveURL(/\/inventory\/live$/);
    await expect(
      page.getByRole('combobox', { name: 'Restaurant' }),
    ).toHaveValue('7');
  });
}
