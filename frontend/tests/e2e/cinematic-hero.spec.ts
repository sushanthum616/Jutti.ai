import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

test('hero actions are available immediately, with the preview in normal page flow', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/');
  const hero = page.locator('.cinematic-hero');
  await expect(hero.getByRole('heading', { level: 1 })).toBeInViewport();
  await expect(
    hero.getByRole('link', { name: 'Explore the demo', exact: true }),
  ).toBeInViewport();
  await expect(
    hero.getByRole('link', { name: 'Sign in', exact: true }),
  ).toBeInViewport();
  await expect(hero.getByText('5,000', { exact: true })).toBeVisible();
  await expect(
    hero.getByText('Grams of rice · sample', { exact: true }),
  ).toBeVisible();
  await expect(page.locator('.pin-spacer')).toHaveCount(0);
  const gap = await page.evaluate(() => {
    const hero = document
      .querySelector('.cinematic-hero')!
      .getBoundingClientRect();
    const next = document.querySelector('#what-we-do')!.getBoundingClientRect();
    return next.top - hero.bottom;
  });
  expect(gap).toBeGreaterThanOrEqual(-1);
  expect(gap).toBeLessThan(100);
});

test('small and medium wheel inputs reverse without a pinned or drifting preview', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/');
  await expect(page.locator('.cinematic-title')).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  const cardBounds = () =>
    page.locator('.main-card').evaluate((card) => {
      const rect = card.getBoundingClientRect();
      return {
        top: rect.top + window.scrollY,
        width: rect.width,
        height: rect.height,
      };
    });
  const initial = await cardBounds();
  const viewport = page.viewportSize()!;
  await page.mouse.move(viewport.width / 2, viewport.height / 2);
  let target = 0;
  for (const delta of [40, 40, 40, 160, 160, -40, -160, -160, -40, -40]) {
    target += delta;
    await page.mouse.wheel(0, delta);
    await expect
      .poll(() => page.evaluate(() => Math.round(window.scrollY)))
      .toBe(target);
    const bounds = await cardBounds();
    expect(bounds.top).toBeCloseTo(initial.top, 0);
    expect(bounds.width).toBeCloseTo(initial.width, 0);
    expect(bounds.height).toBeCloseTo(initial.height, 0);
  }
  // A pause after reversal must not restart or finish a scroll-bound animation.
  await page.waitForTimeout(250);
  const settled = await cardBounds();
  expect(settled.top).toBeCloseTo(initial.top, 0);
  await expect(page.locator('.cinematic-title')).toBeInViewport();
  await expect(page.locator('.pin-spacer')).toHaveCount(0);
});

test('section anchors and returning from sign-in keep the normal document layout', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/');
  const about = page.getByRole('navigation', { name: 'About RestroPilot' });
  await about.getByRole('link', { name: 'What we do' }).click();
  await expect(
    page.getByRole('heading', { name: 'Know where to look.' }),
  ).toBeInViewport();
  await about.getByRole('link', { name: 'How it helps' }).click();
  await expect(page.locator('#how-it-helps h2')).toBeInViewport();
  await about.getByRole('link', { name: 'Sign in', exact: true }).click();
  await expect(
    page.getByRole('heading', { name: 'Welcome back.' }),
  ).toBeVisible();
  await expect(page.locator('.pin-spacer')).toHaveCount(0);
  await page.getByRole('link', { name: 'Back to RestroPilot' }).click();
  await expect(page.locator('.cinematic-title')).toBeVisible();
  await expect(page.locator('.pin-spacer')).toHaveCount(0);
  // Route navigation retains scroll position; native Home still reaches the intro.
  await page.keyboard.press('Control+Home');
  await expect(page.locator('.cinematic-title')).toBeInViewport();
  await expect(page.locator('.cinematic-hero .main-card')).toBeVisible();
});

for (const [label, tabs, path] of [
  ['Explore the demo', 1, /\/dashboard\/demo$/],
  ['Sign in', 2, /\/login$/],
] as const) {
  test(`keyboard users can activate the hero ${label} action`, async ({
    page,
  }) => {
    await page.goto('/');
    await page.getByRole('combobox', { name: 'Color theme' }).focus();
    for (let i = 0; i < tabs; i++) await page.keyboard.press('Tab');
    await expect(
      page
        .locator('.cinematic-hero')
        .getByRole('link', { name: label, exact: true }),
    ).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(path);
    if (label === 'Explore the demo')
      await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
    else
      await expect(
        page.getByRole('heading', { name: 'Welcome back.' }),
      ).toBeVisible();
  });
}

for (const view of [
  { width: 320, height: 800, theme: 'light', motion: 'reduce' },
  { width: 390, height: 844, theme: 'dark', motion: 'no-preference' },
  { width: 640, height: 800, theme: 'light', motion: 'no-preference' },
  { width: 820, height: 900, theme: 'dark', motion: 'reduce' },
  { width: 1024, height: 600, theme: 'dark', motion: 'no-preference' },
  { width: 1440, height: 720, theme: 'light', motion: 'no-preference' },
] as const) {
  test(`hero remains readable at ${view.width}×${view.height}, ${view.theme}, ${view.motion}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: view.width, height: view.height });
    await page.emulateMedia({
      colorScheme: view.theme,
      reducedMotion: view.motion,
    });
    await page.goto('/');
    const hero = page.locator('.cinematic-hero');
    await expect(hero.getByRole('heading', { level: 1 })).toBeVisible();
    await expect(
      hero.getByRole('link', { name: 'Explore the demo', exact: true }),
    ).toBeVisible();
    await expect(
      hero.getByRole('link', { name: 'Sign in', exact: true }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    expect(
      (
        await new AxeBuilder({ page })
          .include('.cinematic-hero')
          .withTags(['wcag2a', 'wcag2aa'])
          .analyze()
      ).violations,
    ).toEqual([]);
    await page.screenshot({
      path: test.info().outputPath(`hero-${view.width}-${view.theme}.png`),
      fullPage: true,
    });
  });
}

test('description stays readable between the phone and tablet breakpoints', async ({
  page,
}) => {
  await page.setViewportSize({ width: 767, height: 900 });
  await page.emulateMedia({
    colorScheme: 'light',
    reducedMotion: 'no-preference',
  });
  await page.goto('/');
  const hero = page.locator('.cinematic-hero');
  await expect(hero.getByText(/This preview uses sample data\./)).toBeVisible();
  await expect(
    hero.getByRole('link', { name: 'Explore the demo', exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: test.info().outputPath('hero-767.png'),
    fullPage: true,
  });
});
