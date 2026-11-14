import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

test('visitors can learn about RestroPilot, inspect sign-in availability and enter the demo', async ({
  page,
}) => {
  const serviceRequests: string[] = [];
  page.on('request', (request) => {
    if (['fetch', 'xhr'].includes(request.resourceType()))
      serviceRequests.push(request.url());
  });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(
    'Run the service.Know the details.',
  );
  await page
    .getByRole('navigation', { name: 'About RestroPilot' })
    .getByRole('link', { name: 'What we do' })
    .click();
  await expect(page).toHaveURL(/\/#what-we-do$/);
  await expect(
    page.getByRole('heading', { name: 'Know where to look.' }),
  ).toBeInViewport();
  await page
    .getByRole('navigation', { name: 'About RestroPilot' })
    .getByRole('link', { name: 'Sign in' })
    .click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(
    page.getByRole('heading', { name: 'Welcome back.' }),
  ).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Check account access' }),
  ).toBeEnabled();
  await page.getByRole('button', { name: 'Check account access' }).click();
  await expect(page.getByRole('status')).toContainText('What’s needed');
  await expect(page.getByText('Sign-in is being set up')).toBeVisible();
  await expect(page.getByRole('textbox')).toHaveCount(0);
  expect(serviceRequests).toEqual([]);

  await page
    .getByRole('link', { name: 'Explore the demo', exact: true })
    .click();
  await expect(page).toHaveURL(/\/dashboard\/demo$/);
  await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await page
    .getByRole('link', { name: /restropilot/ })
    .first()
    .click();
  await expect(page).toHaveURL(/\/$/);
});

test('new users can find invitation setup and continue to real sign-in', async ({
  page,
}) => {
  await page.goto('/');
  await page
    .getByRole('navigation', { name: 'About RestroPilot' })
    .getByRole('link', { name: 'Create account' })
    .click();
  await expect(
    page.getByRole('heading', { name: 'Get an invitation' }),
  ).toBeVisible();
  await page.getByRole('link', { name: 'Continue to sign in' }).click();
  await expect(page).toHaveURL(/\/login$/);
});

for (const theme of ['light', 'dark'] as const) {
  test(`public pages support ${theme} theme and narrow phone/tablet layouts`, async ({
    page,
  }) => {
    test.setTimeout(60_000);
    await page.emulateMedia({ colorScheme: theme });
    for (const width of [320, 820]) {
      await page.setViewportSize({ width, height: 1000 });
      for (const path of ['/', '/login']) {
        await page.goto(path);
        await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
        await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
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
    await page
      .getByRole('combobox', { name: 'Color theme' })
      .selectOption(theme === 'light' ? 'dark' : 'light');
    await page.getByRole('link', { name: 'Back to RestroPilot' }).click();
    await page.reload();
    await expect(page.locator('html')).toHaveAttribute(
      'data-theme',
      theme === 'light' ? 'dark' : 'light',
    );
  });
}

test('cinematic preview uses restaurant content and working workspace links', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  const hero = page.locator('.cinematic-hero');
  await expect(hero.getByText('Inventory', { exact: true })).toBeVisible();
  await expect(
    hero.getByText('Grams of rice · sample', { exact: true }),
  ).toBeVisible();
  await expect(
    hero.getByRole('link', { name: /Explore the demo/ }),
  ).toHaveAttribute('href', '/dashboard/demo');
  await expect(hero.getByRole('link', { name: /Sign in/ })).toHaveAttribute(
    'href',
    '/login',
  );
  await expect(
    hero.getByText(/Sobers|Days Sober|Sponsor Update|App Store/),
  ).toHaveCount(0);
});
