import { test, expect } from '@playwright/test';

test('cinematic desktop scroll reveals the phone and cleans up after navigation', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/');
  await expect(page.locator('.text-track')).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 2200));
  await expect(page.locator('.mockup-scroll-wrapper')).toBeVisible();
  await expect(page.locator('.card-left-text')).toHaveCSS('opacity', '1');
  await page.screenshot({
    path: test.info().outputPath('cinematic-phone.png'),
  });
  await page
    .getByRole('navigation', { name: 'About RestroPilot' })
    .getByRole('link', { name: 'Sign in' })
    .click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.locator('.pin-spacer')).toHaveCount(0);
});
