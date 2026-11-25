import { test, expect } from '@playwright/test';

test('landing product video plays, jumps between chapters and pauses', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/');
  const chapters = page.getByRole('group', { name: 'Demo chapters' });
  await chapters.getByRole('button', { name: /Approve/ }).click();
  await expect(
    chapters.getByRole('button', { name: /Approve/ }),
  ).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: 'Pause demo' }).click();
  await expect(page.getByRole('button', { name: 'Play demo' })).toBeVisible();
  await page.screenshot({
    path: test.info().outputPath('landing-video.png'),
  });
});

test('reduced motion freezes the demo on its finished frame', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Play demo' })).toBeVisible();
  await expect(
    page
      .getByRole('group', { name: 'Demo chapters' })
      .getByRole('button', { name: /Approve/ }),
  ).toHaveAttribute('aria-pressed', 'true');
});
