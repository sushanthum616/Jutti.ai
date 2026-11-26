import { test, expect, type Page } from '@playwright/test';
import { restaurants } from '../liveFixtures';
import { menus, preview } from '../shortageFixtures';
import {
  expectNoA11yViolations,
  expectNoHorizontalOverflow,
} from './support/a11y';
import { chooseRestaurant, restaurantChoice } from './support/live';

const QUANTITY = 'Whole quantity for Rice side (menu #2)';

/** Add menu item #2 ("Rice side") through the picker dialog and set its quantity. */
async function planRiceSide(page: Page, quantity: string) {
  await page.getByRole('button', { name: 'Add menu item' }).click();
  await page
    // Desktop popover "Choose a menu item"; phone sheet "Add a menu item".
    .getByRole('dialog', { name: /^(Choose|Add) a menu item$/ })
    .getByRole('button', { name: /^Rice side #2/ })
    .click();
  await page.getByRole('textbox', { name: QUANTITY }).fill(quantity);
}

/** Desktop: "Ingredients for this plan" table; phones: a list with the same name. */
const results = (page: Page) =>
  page
    .getByRole('table', { name: 'Ingredients for this plan' })
    .or(page.getByRole('list', { name: 'Ingredients for this plan' }))
    .filter({ visible: true });

test('manual shortage plan preserves exact stock states and supports keyboard and mobile layouts', async ({
  page,
  isMobile,
}) => {
  const requests: { method: string; url: string; body: unknown }[] = [];
  await page.route('**/api/v1/restaurants**', async (route) => {
    const request = route.request();
    if (request.url().endsWith('/restaurants'))
      return route.fulfill({ json: restaurants });
    if (request.url().endsWith('/menu-items'))
      return route.fulfill({
        json: request.url().includes('/7/') ? menus : [],
      });
    requests.push({
      method: request.method(),
      url: request.url(),
      body: request.postDataJSON(),
    });
    await route.fulfill({ json: preview });
  });
  await page.goto('/inventory/shortages');
  await chooseRestaurant(page, 'River Kitchen');
  await planRiceSide(page, '60');
  // Planning is local; nothing is sent until the preview is requested.
  expect(requests).toEqual([]);
  await page
    .getByRole('region', { name: 'Menu plan' })
    .getByRole('button', { name: 'Preview shortages' })
    .focus();
  await page.keyboard.press('Enter');
  const result = results(page);
  await expect(result).toBeVisible();
  // Exact quantities, a recorded zero kept apart from unknown stock.
  await expect(result).toContainText('9007199254740993.0001 grams');
  await expect(result).toContainText('0.00 grams');
  await expect(result).toContainText(/no (saved )?stock record/);
  await expect(result).toContainText('Unknown');
  await expect(
    page.getByRole('region', { name: 'Shortage preview' }),
  ).toContainText(/Submitted plan:\s*Rice side #2 × 60/);
  // Dev StrictMode may replay one cancelled request.
  expect(requests.length).toBeGreaterThan(0);
  expect(requests.length).toBeLessThanOrEqual(2);
  expect(
    requests.every(
      (request) =>
        request.method === 'POST' &&
        request.url.endsWith('/restaurants/7/inventory/shortages/preview'),
    ),
  ).toBe(true);
  for (const request of requests)
    expect(request.body).toEqual({ items: preview.items });
  await expectNoA11yViolations(page);
  await expectNoHorizontalOverflow(page);
  await page.screenshot({
    path: test.info().outputPath('live-shortage.png'),
    fullPage: true,
  });
  if (!isMobile) {
    // The shortfall is signed, and the wide table scrolls by keyboard.
    await expect(result).toContainText('−9007199254740993.0001 grams');
    const scroller = page.getByRole('region', {
      name: 'Ingredient shortage results',
    });
    await scroller.focus();
    await expect(scroller).toBeFocused();
    await page.keyboard.press('ArrowRight');
  }
  // Editing the plan clears the last result.
  await page.getByRole('textbox', { name: QUANTITY }).fill('61');
  await expect(result).toHaveCount(0);
  await chooseRestaurant(page, 'Harbor Cafe');
  await expect(page.getByRole('textbox', { name: QUANTITY })).toHaveCount(0);
  await expect(page.getByText(/9007199254740993/)).toHaveCount(0);
});

test('failed preview keeps the manual plan and recovers by explicit retry', async ({
  page,
}) => {
  let fail = true;
  await page.route('**/api/v1/restaurants**', async (route) => {
    if (route.request().url().endsWith('/restaurants'))
      return route.fulfill({ json: restaurants });
    if (route.request().url().endsWith('/menu-items'))
      return route.fulfill({ json: menus });
    await route.fulfill(
      fail
        ? {
            status: 500,
            json: { detail: 'Unable to calculate inventory shortages.' },
          }
        : { json: preview },
    );
  });
  await page.goto('/inventory/shortages');
  await chooseRestaurant(page, 'River Kitchen');
  await planRiceSide(page, '60');
  await page
    .getByRole('region', { name: 'Menu plan' })
    .getByRole('button', { name: 'Preview shortages' })
    .click();
  await expect(page.getByRole('alert')).toContainText('500');
  await expect(results(page)).toHaveCount(0);
  // The failed preview keeps the plan.
  await expect(page.getByRole('textbox', { name: QUANTITY })).toHaveValue('60');
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(results(page)).toContainText('9007199254740993.0001 grams');
  await page.reload();
  // A reload forgets the selection: no restaurant is pressed.
  await expect(restaurantChoice(page, 'River Kitchen')).toHaveAttribute(
    'aria-pressed',
    'false',
  );
});
