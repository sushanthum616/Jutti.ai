import { test, expect } from '@playwright/test';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';

// The JUTTI.AI shell: a fixed "Main" sidebar above 600px, and on phones a floating
// "Tabs" bar whose More button opens the "All pages" sheet. The design is light-only
// (no theme picker), so there is no theme coverage here.

const PAGE_LABELS = [
  'Home',
  'Ask JUTTI.AI',
  'Inventory',
  'Shortages',
  'Usage',
  'Orders',
  'Forecasts',
  'Menu performance',
  'Profit & loss',
  'Reports',
  'Connections',
];

function escape(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

test('desktop sidebar lists every page and marks the current one', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto('/dashboard/demo');
  const nav = page.getByRole('navigation', { name: 'Main' });
  await expect(nav).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Tabs' })).toBeHidden();
  // Prefix match: a link's name can carry its badge ("Shortages 3 new").
  for (const label of PAGE_LABELS)
    await expect(
      nav.getByRole('link', { name: new RegExp(`^${escape(label)}`) }),
    ).toBeVisible();
  // The demo dashboard belongs to the Home section.
  await expect(
    nav.getByRole('link', { name: 'Home', exact: true }),
  ).toHaveAttribute('aria-current', 'page');
  await nav
    .getByRole('link', { name: 'Menu performance', exact: true })
    .click();
  await expect(page).toHaveURL(/\/menu$/);
  await expect(
    nav.getByRole('link', { name: 'Menu performance', exact: true }),
  ).toHaveAttribute('aria-current', 'page');
});

test('phone More sheet traps focus, closes with Escape and navigates', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/dashboard/demo');
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeHidden();
  const tabs = page.getByRole('navigation', { name: 'Tabs' });
  await expect(tabs).toBeVisible();
  const more = tabs.getByRole('button', { name: 'More' });
  await more.click();
  const sheet = page.getByRole('dialog', { name: 'All pages' });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole('button', { name: 'Close' })).toBeFocused();
  // Tab cycles inside the sheet, never back into the page behind it.
  for (let i = 0; i < 15; i += 1) {
    await page.keyboard.press('Tab');
    expect(
      await sheet.evaluate((node) => node.contains(document.activeElement)),
    ).toBe(true);
  }
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await expect(more).toBeFocused();

  await more.click();
  await sheet
    .getByRole('link', { name: 'Menu performance', exact: true })
    .click();
  await expect(page).toHaveURL(/\/menu$/);
  await expect(sheet).toHaveCount(0);
  expect(await page.evaluate(() => document.body.style.overflow)).not.toBe(
    'hidden',
  );
});

test('phone tabs link to Chat, Dashboard and Alerts', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/menu');
  const tabs = page.getByRole('navigation', { name: 'Tabs' });
  for (const [label, url] of [
    ['Chat', /\/assistant$/],
    ['Dashboard', /\/dashboard\/live$/],
    ['Alerts', /\/inventory\/shortages$/],
  ] as const) {
    await tabs.getByRole('link', { name: new RegExp(`^${label}`) }).click();
    await expect(page).toHaveURL(url);
    await expect(
      tabs.getByRole('link', { name: new RegExp(`^${label}`) }),
    ).toHaveAttribute('aria-current', 'page');
  }
});

test('demo screens stay accessible and fit narrow phones and tablets', async ({
  page,
}) => {
  test.setTimeout(150_000);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  for (const width of [320, 820]) {
    await page.setViewportSize({ width, height: 1000 });
    for (const path of [
      '/dashboard/demo',
      '/orders',
      '/inventory',
      '/finance',
      '/forecast',
      '/menu',
      '/assistant',
      '/connection',
      '/account',
    ]) {
      await page.goto(path);
      // Pages render a desktop and a phone header; one of them is hidden.
      await expect(
        page.locator('h1').filter({ visible: true }).first(),
      ).toBeVisible();
      await expectNoHorizontalOverflow(page);
      if (width === 320) await expectNoA11yViolations(page);
    }
  }
});
