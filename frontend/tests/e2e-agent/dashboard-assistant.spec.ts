import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const backend = 'http://127.0.0.1:8000/api/v1';
const agent = 'http://127.0.0.1:8001/api/v1/agent/query';
const restaurant = {
  id: 1,
  name: 'Synthetic verification restaurant',
  currency: 'USD',
  timezone: 'America/Los_Angeles',
  created_at: '2026-01-01T00:00:00Z',
};
const summary = {
  restaurant_id: 1,
  currency: 'USD',
  timezone: 'America/Los_Angeles',
  start_date: '2026-01-15',
  end_date: '2026-01-15',
  completed_order_count: 1,
  sales_revenue: '27.00',
};
const answer = {
  run_id: 'paired-verification',
  generated_at: '2026-01-16T12:00:00Z',
  answer:
    'On January 15, 2026, recorded sales were $27.00 from 1 completed order.',
  evidence: [
    {
      tool: 'get_sales_for_dates',
      label: 'Completed orders · Jan 15, 2026',
      value: '1',
      href: '/dashboard/live',
    },
    {
      tool: 'get_sales_for_dates',
      label: 'Sales revenue · Jan 15, 2026',
      value: '$27.00',
      href: '/dashboard/live',
    },
  ],
  recommendation: null,
};
const question = 'What were completed sales on January 15, 2026?';
async function openAssistant(page: Page, isMobile: boolean) {
  if (
    isMobile ||
    (await page.getByRole('button', { name: 'Open navigation' }).isVisible())
  )
    await page.getByRole('button', { name: 'Open navigation' }).click();
  await page
    .getByRole('link', { name: 'Ask RestroPilot', exact: false })
    .click();
  await expect(
    page.getByRole('textbox', { name: 'Your question' }),
  ).toBeVisible();
}
async function ask(page: Page) {
  await page.getByRole('textbox', { name: 'Your question' }).fill(question);
  await page
    .getByRole('button', { name: 'Send question', exact: true })
    .click();
}
async function choosePeriod(page: Page) {
  await page.goto('/dashboard/live');
  await page
    .getByRole('combobox', { name: 'Restaurant', exact: true })
    .selectOption('1');
  await page.getByLabel('Start date').fill('2026-01-15');
  await page.getByLabel('End date').fill('2026-01-15');
  await page.getByRole('button', { name: 'Load summary' }).click();
}
test.beforeEach(async ({ page }) => {
  await page.route(`${backend}/restaurants`, (route) =>
    route.fulfill({ json: [restaurant] }),
  );
});

test('same scoped dashboard and Assistant evidence navigate together while analytics remain demo', async ({
  page,
  isMobile,
}) => {
  const backendReads: string[] = [];
  await page.route(`${backend}/restaurants/1/dashboard/summary?**`, (route) => {
    backendReads.push(route.request().url());
    return route.fulfill({ json: summary });
  });
  await page.route(agent, async (route) => {
    expect(route.request().postDataJSON()).toEqual({ question });
    await route.fulfill({ json: answer });
  });
  await choosePeriod(page);
  await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();
  expect(
    backendReads.every(
      (url) =>
        url ===
        `${backend}/restaurants/1/dashboard/summary?start_date=2026-01-15&end_date=2026-01-15`,
    ),
  ).toBe(true);
  await openAssistant(page, isMobile);
  await expect(
    page.getByRole('note', { name: 'Assistant restaurant scope' }),
  ).toContainText('Synthetic verification restaurant (#1)');
  await ask(page);
  await expect(page.getByText(answer.answer, { exact: true })).toBeVisible();
  await expect(
    page.getByText('218 expected orders', { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole('button', { name: 'Approve', exact: true }),
  ).toHaveCount(0);
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .analyze();
  expect(result.violations).toEqual([]);
  await page
    .getByRole('link', { name: /Sales revenue · Jan 15, 2026/ })
    .click();
  await expect(page).toHaveURL(/\/dashboard\/live$/);
  await expect(
    page.getByRole('combobox', { name: 'Restaurant', exact: true }),
  ).toHaveValue('1');
  // The current evidence contract carries no structured dates: ask the user to enter them.
  await expect(page.getByLabel('Start date')).toHaveValue('');
  await page.getByLabel('Start date').fill('2026-01-15');
  await page.getByLabel('End date').fill('2026-01-15');
  await page.getByRole('button', { name: 'Load summary' }).click();
  await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();
  await page.goto('/dashboard/demo');
  await expect(page.getByText('$29,750', { exact: true })).toBeVisible();
});

test('unavailable backend yields dashboard error and an Assistant answer with no fabricated evidence', async ({
  page,
  isMobile,
}) => {
  await page.route(`${backend}/restaurants/1/dashboard/summary?**`, (route) =>
    route.fulfill({ status: 503, json: { detail: 'Unavailable' } }),
  );
  await page.route(agent, (route) =>
    route.fulfill({
      json: {
        ...answer,
        answer:
          'Sales data is unavailable: the sales service could not be reached.',
        evidence: [],
      },
    }),
  );
  await choosePeriod(page);
  await expect(page.getByRole('alert')).toContainText('503');
  await expect(page.getByText('USD 27.00', { exact: true })).toHaveCount(0);
  await openAssistant(page, isMobile);
  await ask(page);
  await expect(page.getByText(/Sales data is unavailable:/)).toBeVisible();
  await expect(page.locator('.evidence-block')).toHaveCount(0);
});

test('agent offline, busy and unavailable preserve the question and can retry successfully', async ({
  page,
}) => {
  let attempts = 0;
  await page.route(agent, async (route) => {
    attempts++;
    if (attempts === 1) await route.abort('connectionrefused');
    else if (attempts < 4)
      await route.fulfill({
        status: attempts === 2 ? 429 : 503,
        json: { detail: 'private stack trace' },
      });
    else await route.fulfill({ json: answer });
  });
  await page.goto('/assistant');
  await ask(page);
  for (const text of [
    'Unable to connect to the assistant',
    'busy (429)',
    'unavailable right now (503)',
  ]) {
    await expect(page.getByRole('alert')).toContainText(text);
    await expect(page.getByRole('alert')).not.toContainText(
      'private stack trace',
    );
    await expect(
      page.getByRole('textbox', { name: 'Your question' }),
    ).toHaveValue(question);
    await expect(page.locator('.evidence-block')).toHaveCount(0);
    await page
      .getByRole('button', { name: 'Send question', exact: true })
      .click();
  }
  await expect(page.getByText(answer.answer, { exact: true })).toBeVisible();
});

test('dashboard and Assistant enforce independent deadlines and allow explicit retry', async ({
  page,
  isMobile,
}) => {
  await page.clock.install();
  let summaryAttempts = 0;
  let backendRecovered = false;
  await page.route(`${backend}/restaurants/1/dashboard/summary?**`, (route) => {
    summaryAttempts++;
    if (backendRecovered) return route.fulfill({ json: summary });
    // Hold reads (including StrictMode's setup replay) until the 15-second deadline.
  });
  let agentAttempts = 0;
  await page.route(agent, (route) => {
    agentAttempts++;
    if (agentAttempts > 1) return route.fulfill({ json: answer });
  });
  await choosePeriod(page);
  await expect.poll(() => summaryAttempts).toBeGreaterThanOrEqual(1);
  await page.clock.fastForward(15_001);
  await expect(page.getByRole('alert')).toContainText('timed out');
  backendRecovered = true;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();
  await openAssistant(page, isMobile);
  await ask(page);
  await expect.poll(() => agentAttempts).toBe(1);
  await page.clock.fastForward(15_001);
  await expect(page.getByText(/Waiting for the manager agent/)).toBeVisible();
  await page.clock.fastForward(75_000);
  await expect(page.getByRole('alert')).toContainText('90 seconds');
  await expect(
    page.getByRole('textbox', { name: 'Your question' }),
  ).toHaveValue(question);
  await page
    .getByRole('button', { name: 'Send question', exact: true })
    .click();
  await expect(page.getByText(answer.answer, { exact: true })).toBeVisible();
});

test('cancelling a suggested question preserves it and does not invent evidence', async ({
  page,
}) => {
  await page.route(agent, () => {});
  await page.goto('/assistant');
  await page.getByRole('button', { name: /Review completed sales/ }).click();
  await page
    .getByRole('button', { name: 'Cancel request', exact: true })
    .click();
  await expect(page.getByRole('alert')).toContainText('cancelled');
  await expect(
    page.getByRole('textbox', { name: 'Your question' }),
  ).toHaveValue('What were completed sales yesterday?');
  await expect(
    page.getByRole('button', { name: 'Send question', exact: true }),
  ).toBeEnabled();
  await expect(page.locator('.evidence-block')).toHaveCount(0);
});

test('stock evidence opens live inventory and retains the selected restaurant', async ({
  page,
  isMobile,
}) => {
  const reads: string[] = [];
  await page.route(`${backend}/restaurants/1/ingredients`, (route) => {
    reads.push(route.request().url());
    return route.fulfill({
      json: [
        {
          id: 1,
          restaurant_id: 1,
          name: 'Rice',
          unit: 'grams',
          unit_cost: '0.0030',
          is_active: true,
        },
      ],
    });
  });
  await page.route(`${backend}/restaurants/1/inventory`, (route) => {
    reads.push(route.request().url());
    return route.fulfill({
      json: [
        {
          id: 1,
          restaurant_id: 1,
          ingredient_id: 1,
          quantity_on_hand: '5000.0000',
          updated_at: '2026-01-15T18:00:00Z',
        },
      ],
    });
  });
  await page.route(agent, (route) =>
    route.fulfill({
      json: {
        ...answer,
        answer: 'Rice on hand is 5,000 grams.',
        evidence: [
          {
            tool: 'get_stock_levels',
            label: 'Rice · on hand',
            value: '5,000 grams',
            href: '/inventory/live',
          },
        ],
      },
    }),
  );
  await page.goto('/dashboard/live');
  await page
    .getByRole('combobox', { name: 'Restaurant', exact: true })
    .selectOption('1');
  await openAssistant(page, isMobile);
  await page
    .getByRole('textbox', { name: 'Your question' })
    .fill('How much rice is on hand?');
  await page
    .getByRole('button', { name: 'Send question', exact: true })
    .click();
  await expect(
    page.getByText('Rice on hand is 5,000 grams.', { exact: true }),
  ).toBeVisible();
  const stockLink = page.getByRole('link', { name: /Rice · on hand/ });
  await expect(stockLink).toHaveAttribute('href', '/inventory/live');
  await stockLink.click();
  await expect(page).toHaveURL(/\/inventory\/live$/);
  await expect(
    page.getByRole('combobox', { name: 'Restaurant', exact: true }),
  ).toHaveValue('1');
  const rice = page.getByRole('row').filter({ hasText: 'Rice' });
  await expect(rice).toContainText('5000.00');
  await expect(rice).toContainText('grams');
  await expect(page.getByText('Mozzarella', { exact: true })).toHaveCount(0);
  expect(reads).toContain(`${backend}/restaurants/1/inventory`);
  expect(reads).toContain(`${backend}/restaurants/1/ingredients`);
});
