import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

test('visitors can learn about JUTTI.AI, inspect sign-in availability and enter the demo', async ({
  page,
}) => {
  const serviceRequests: string[] = [];
  page.on('request', (request) => {
    if (['fetch', 'xhr'].includes(request.resourceType()))
      serviceRequests.push(request.url());
  });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveAccessibleName(
    /Your POS shows the numbers\./,
  );
  const nav = page.getByRole('navigation', { name: 'Site' });
  await nav.getByRole('link', { name: 'Agents' }).click();
  await expect(page).toHaveURL(/\/#crew$/);
  await expect(
    page.getByRole('heading', { name: 'Three agents. One answer.' }),
  ).toBeInViewport();
  await nav.getByRole('link', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(
    page.getByRole('heading', { name: 'Welcome to JUTTI.AI' }),
  ).toBeVisible();
  const form = page.getByRole('form', { name: 'Log in' });
  await form.getByRole('button', { name: 'Log in', exact: true }).click();
  await expect(page.getByRole('status')).toContainText(
    'Sign-in is being set up',
  );
  expect(serviceRequests).toEqual([]);

  await page.getByRole('link', { name: 'Explore now' }).click();
  await expect(page).toHaveURL(/\/dashboard\/demo$/);
});

test('new users find the invitation request and can switch back to log in', async ({
  page,
}) => {
  await page.goto('/');
  await page
    .getByRole('navigation', { name: 'Site' })
    .getByRole('link', { name: 'Start free' })
    .click();
  await expect(page).toHaveURL(/\/register$/);
  const form = page.getByRole('form', { name: 'Sign up' });
  await form.getByRole('button', { name: /Create account/ }).click();
  await expect(page.getByText('Get an invitation')).toBeVisible();
  await page
    .getByRole('button', { name: 'Already invited? Continue to sign in' })
    .click();
  await expect(page.getByRole('form', { name: 'Log in' })).toBeVisible();
});

test('Book a demo opens the local-only demo calendar', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.getByRole('link', { name: 'Book a demo' }).first().click();
  const dialog = page.getByRole('dialog', { name: 'Schedule a demo' });
  await expect(dialog).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
});

test('public pages fit narrow phone/tablet widths and pass axe', async ({
  page,
}) => {
  test.setTimeout(60_000);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  for (const width of [320, 390, 820]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const path of ['/', '/login', '/register']) {
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      ).toBe(true);
      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa'])
        .analyze();
      expect(results.violations).toEqual([]);
    }
  }
});
