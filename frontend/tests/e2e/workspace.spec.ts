import { test, expect } from '@playwright/test';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';

test('dashboard period picker, chart metric, and CSV export', async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, 'The phone dashboard has its own header and controls');
  await page.goto('/dashboard/demo');
  await expect(page.getByText('$29,750', { exact: true })).toBeVisible();

  // Demo mode anchors the picker to the sample snapshot's last day (2026-09-22),
  // so the picker's range and the sample data's label agree.
  const period = page.getByRole('button', { name: /vs previous period$/ });
  const picker = page.getByRole('dialog', { name: 'Choose sales dates' });
  const preset = (name: string) => picker.getByRole('button', { name });
  await expect(period).toHaveAccessibleName(/^Sep 16 – Sep 22/);
  await expect(page.getByText('Sample data · Sep 16 – 22, 2026')).toBeVisible();
  await period.click();
  await expect(preset('Last 7 days')).toHaveAttribute('aria-pressed', 'true');
  // Cancel discards the draft range.
  await preset('Last 30 days').click();
  await picker.getByRole('button', { name: 'Cancel' }).click();
  await expect(picker).toHaveCount(0);
  await period.click();
  await expect(preset('Last 7 days')).toHaveAttribute('aria-pressed', 'true');
  // Show sales applies it.
  await preset('Last 30 days').click();
  await picker.getByRole('button', { name: 'Show sales' }).click();
  await expect(picker).toHaveCount(0);
  await expect(period).toHaveAccessibleName(/^Aug 24 – Sep 22/);
  await expect(
    page.getByText('Sample data · Aug 24 – Sep 22, 2026'),
  ).toBeVisible();
  await period.click();
  await expect(preset('Last 30 days')).toHaveAttribute('aria-pressed', 'true');
  await page.keyboard.press('Escape');
  await expect(picker).toHaveCount(0);

  const metric = page.getByRole('radiogroup', { name: 'Chart metric' });
  await metric.getByRole('radio', { name: 'Orders' }).click();
  await expect(metric.getByRole('radio', { name: 'Orders' })).toBeChecked();

  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export report' }).click();
  expect((await download).suggestedFilename()).toBe('jutti-overview.csv');
});

test('inventory filter, stock details, empty search and no horizontal overflow', async ({
  page,
  isMobile,
}) => {
  await page.goto('/inventory');
  // Desktop renders a table; phones render a list of row buttons.
  const item = (name: string) =>
    isMobile
      ? page
          .getByRole('list', { name: 'Ingredients' })
          .getByRole('button', { name: new RegExp(`^${name}`) })
      : page
          .getByRole('table', { name: 'Ingredients' })
          .getByRole('rowheader', { name: new RegExp(`^${name}`) });
  await expect(item('Mozzarella')).toBeVisible();
  await expect(item('Beef patties')).toBeVisible();
  await page
    .getByRole('button', { name: 'Needs attention', exact: true })
    .click();
  await expect(item('Beef patties')).toHaveCount(0);
  await (
    isMobile
      ? item('Mozzarella')
      : page.getByRole('button', { name: 'View Mozzarella', exact: true })
  ).click();
  const details = page.getByRole('dialog', { name: 'Mozzarella' });
  await expect(details).toContainText('Valley Dairy Co.');
  await page.keyboard.press('Escape');
  await expect(details).toHaveCount(0);
  await page
    .getByRole('searchbox', { name: 'Search name or ingredient ID' })
    .fill('not-an-ingredient');
  await expect(page.getByText('No matching ingredients')).toBeVisible();
  await expectNoHorizontalOverflow(page);
});

test('phone chat keeps file, invoice and history buttons after the first question', async ({
  page,
  isMobile,
}) => {
  test.skip(!isMobile, 'Phone layout only');
  await page.goto('/assistant');
  await page
    .getByRole('button', { name: 'Which ingredients are running low?' })
    .click();
  await expect(
    page.getByRole('button', { name: 'Attach a CSV or Excel file' }),
  ).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Add a supplier invoice photo' }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Chat history' }).click();
  const history = page.getByRole('dialog', { name: 'Chat history' });
  await expect(history).toBeVisible();
  await expect(
    history.getByText('Which ingredients are running low?'),
  ).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(history).toHaveCount(0);
  await expectNoHorizontalOverflow(page);
});

test('assistant evidence and explicit approval', async ({ page, isMobile }) => {
  await page.goto('/assistant');
  await page
    .getByRole('button', { name: 'Which ingredients are running low?' })
    .click();
  // Desktop shows the evidence panel; phones open it from the header's Show evidence.
  if (isMobile) {
    await page.getByRole('button', { name: 'Show evidence' }).click();
    const sources = page.getByRole('dialog');
    await expect(
      sources.getByText('8 kg on hand', { exact: true }),
    ).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(sources).toHaveCount(0);
  } else {
    await expect(
      page
        .getByRole('complementary', { name: 'Evidence' })
        .getByText('8 kg on hand', { exact: true }),
    ).toBeVisible();
  }
  await expect(
    page.getByRole('heading', { name: 'Review mozzarella replenishment' }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  const decision = page.getByRole('dialog');
  await expect(decision).toBeVisible();
  await decision
    .getByRole('button', { name: /Confirm|Approve/ })
    .last()
    .click();
  await expect(decision).toHaveCount(0);
  await expect(page.getByText(/No purchase was placed/)).toBeVisible();
});

test('menu category filter and accessible scatter chart', async ({ page }) => {
  await page.goto('/menu');
  await expect(
    page.getByRole('heading', { level: 1, name: /Three stars carry the menu/ }),
  ).toBeVisible();
  const category = page.getByRole('group', { name: 'Category' });
  await category.getByRole('button', { name: 'Salads', exact: true }).click();
  await expect(
    category.getByRole('button', { name: 'Salads', exact: true }),
  ).toHaveAttribute('aria-pressed', 'true');
  // The scatter chart always plots every dish; only the dish list is filtered.
  const dishes = page
    .getByLabel('Dishes', { exact: true })
    .filter({ visible: true });
  await expect(
    dishes.getByRole('button', { name: 'Open Caesar Salad details' }),
  ).toBeVisible();
  await expect(
    dishes.getByRole('button', { name: 'Open Margherita Pizza details' }),
  ).toHaveCount(0);
  await expectNoA11yViolations(page);
});

test('screens load at the target viewport', async ({ page }) => {
  for (const path of [
    '/dashboard/demo',
    '/orders',
    '/inventory',
    '/finance',
    '/forecast',
    '/menu',
    '/assistant',
    '/connection',
  ]) {
    await page.goto(path);
    await expect(
      page.locator('h1').filter({ visible: true }).first(),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page);
  }
});
