import { test, expect } from '@playwright/test';

test('desktop sidebar collapses, restores and opens working quick search', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto('/dashboard/demo');
  const nav = page.getByRole('navigation', { name: 'Main navigation' });
  await expect(nav).toBeVisible();
  await page.getByRole('button', { name: 'Collapse sidebar' }).click();
  await expect(nav).toHaveCount(0);
  await page.getByRole('button', { name: 'Expand sidebar' }).click();
  await expect(nav).toBeVisible();
  await page.getByRole('button', { name: /Quick search/ }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});
