import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { restaurants } from '../liveFixtures';
import { assessment, history, waste } from '../reportFixtures';
for (const theme of ['light', 'dark'] as const) {
  test(`inventory reports ${theme}: scoped history, waste, empty and retry`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme: theme });
    let fail = true;
    await page.route('**/api/v1/restaurants**', (route) => {
      const url = route.request().url();
      if (url.endsWith('/restaurants'))
        return route.fulfill({ json: restaurants });
      if (url.includes('/12/'))
        return route.fulfill({
          json: { ...assessment, restaurant_id: 12, ingredients: [] },
        });
      if (url.includes('/low-stock'))
        return route.fulfill({ json: assessment });
      if (url.includes('/history?')) return route.fulfill({ json: history });
      if (url.includes('/waste?')) {
        if (fail)
          return route.fulfill({
            status: 503,
            json: { detail: 'private error' },
          });
        expect(url).toContain('start_date=2026-01-14&end_date=2026-01-15');
        return route.fulfill({ json: waste });
      }
      return route.abort();
    });
    await page.goto('/inventory/reports');
    await page
      .getByRole('combobox', { name: 'Restaurant', exact: true })
      .selectOption('7');
    await expect(page.getByText('Low stock', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Inspect ingredient #3' }).click();
    await expect(
      page.getByText('Damaged packaging', { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Older movements' }),
    ).toBeDisabled();
    await page.getByLabel('Waste start date').fill('2026-01-14');
    await page.getByLabel('Waste end date').fill('2026-01-15');
    await page.getByRole('button', { name: 'Load waste report' }).click();
    await expect(page.getByRole('alert')).toContainText('503');
    await expect(page.getByRole('alert')).not.toContainText('private');
    fail = false;
    await page.getByRole('button', { name: 'Try again' }).click();
    await expect(
      page.getByText('Gross recorded waste: 0.50 grams', { exact: true }),
    ).toBeVisible();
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
      path: test.info().outputPath(`reports-${theme}.png`),
      fullPage: true,
    });
    await page
      .getByRole('combobox', { name: 'Restaurant', exact: true })
      .selectOption('12');
    await expect(page.getByText('No ingredients recorded')).toBeVisible();
    await expect(
      page.getByText('Damaged packaging', { exact: true }),
    ).toHaveCount(0);
  });
}
