import { test, expect } from '@playwright/test';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';

// The JUTTI.AI redesign is light-only; prefers-color-scheme does not change it.
test('product redesign: public, overview and Assistant', async ({
  page,
  isMobile,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  for (const [name, path] of [
    ['landing', '/'],
    ['overview', '/dashboard/demo'],
    ['assistant', '/assistant'],
    ['login', '/login'],
  ]) {
    await page.goto(path);
    await expect(
      page.getByRole('heading', { level: 1 }).filter({ visible: true }).first(),
    ).toBeVisible();
    if (name === 'overview') {
      await expect(
        page.getByText('$29,750', { exact: true }).first(),
      ).toBeVisible();
      if (!isMobile) {
        const metric = page.getByRole('radiogroup', { name: 'Chart metric' });
        await metric.getByRole('radio', { name: 'Orders' }).click();
        await expect(
          metric.getByRole('radio', { name: 'Orders' }),
        ).toBeChecked();
        await metric.getByRole('radio', { name: 'Revenue' }).click();
        await expect(
          metric.getByRole('radio', { name: 'Revenue' }),
        ).toBeChecked();
      }
    }
    if (name === 'assistant') {
      await expect(
        page.getByRole('textbox', { name: 'Message JUTTI.AI' }),
      ).toBeVisible();
      await expect(
        page.getByRole('region', { name: 'Try asking' }).getByRole('button'),
      ).toHaveCount(4);
    }
    await expectNoHorizontalOverflow(page);
    await expectNoA11yViolations(page);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({
      path: test.info().outputPath(`${name}.png`),
      fullPage: true,
    });
  }
});
