import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
for (const theme of ['light', 'dark'] as const) {
  for (const [name, path] of [
    ['landing', '/'],
    ['overview', '/dashboard/demo'],
    ['assistant', '/assistant'],
    ['login', '/login'],
  ] as const) {
    test(`product redesign ${theme}: ${name}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      if (name === 'overview') {
        await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
        await page.getByRole('button', { name: 'Open navigation' }).click();
        const navigation = page.getByRole('dialog', { name: 'Navigation' });
        await expect(navigation).toBeVisible();
        await navigation
          .getByText('Integration previews', { exact: true })
          .click();
        await expect(
          navigation.getByRole('link', {
            name: 'Saved orders preview',
            exact: true,
          }),
        ).toBeVisible();
        await page.keyboard.press('Escape');
        await expect(navigation).toHaveCount(0);
        await page.getByRole('button', { name: 'Orders', exact: true }).click();
        await expect(
          page.getByRole('button', { name: 'Orders', exact: true }),
        ).toHaveAttribute('aria-pressed', 'true');
        await page
          .getByRole('button', { name: 'Revenue', exact: true })
          .click();
      }
      if (name === 'assistant') {
        await expect(
          page.getByRole('textbox', { name: 'Your question' }),
        ).toBeVisible();
        await page.getByRole('button', { name: /Check your stock/ }).click();
        await expect(page.locator('.evidence-block')).toBeVisible();
      }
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
        path: test.info().outputPath(`${name}-${theme}.png`),
        fullPage: true,
      });
    });
  }
}
