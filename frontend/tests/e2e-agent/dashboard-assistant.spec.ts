import { test, expect, type Page, type Route } from '@playwright/test';
import { expectNoA11yViolations, settleAnimations } from '../e2e/support/a11y';
import { chooseRestaurant, restaurantChoice } from '../e2e/support/live';

// Real agent transport (POST /agent/query/stream, NDJSON; contract:
// docs/agent-stream-api-contract.md) with demo analytics. Both service origins are
// intercepted, so no backend, model or database is needed.

const backend = 'http://127.0.0.1:8000/api/v1';
const agentStream = 'http://127.0.0.1:8001/api/v1/agent/query/stream';
const restaurant = {
  id: 1,
  name: 'Synthetic verification restaurant',
  currency: 'USD',
  timezone: 'America/Los_Angeles',
  created_at: '2026-01-01T00:00:00Z',
};
// "Today" is Friday 16 Jan 2026, so the dashboard's default "This week" is 12–16 Jan.
const TODAY = new Date('2026-01-16T12:00:00-08:00');
const WEEK = { start_date: '2026-01-12', end_date: '2026-01-16' };
const summary = {
  restaurant_id: 1,
  currency: 'USD',
  timezone: 'America/Los_Angeles',
  ...WEEK,
  completed_order_count: 1,
  sales_revenue: '27.00',
};
const answer = {
  run_id: 'paired-verification',
  generated_at: '2026-01-16T12:00:00Z',
  answer:
    'From January 12 to 16, 2026, recorded sales were $27.00 from 1 completed order.',
  evidence: [
    {
      tool: 'get_sales_for_dates',
      label: 'Completed orders · Jan 12–16, 2026',
      value: '1',
      href: '/dashboard/live',
    },
    {
      tool: 'get_sales_for_dates',
      label: 'Sales revenue · Jan 12–16, 2026',
      value: '$27.00',
      href: '/dashboard/live',
    },
  ],
  recommendation: null,
};
const question = 'What were completed sales this week?';
const runId = answer.run_id;

type StreamEvent = Record<string, unknown>;
const ndjson = (events: StreamEvent[]) =>
  events.map((event) => JSON.stringify(event)).join('\n') + '\n';

/** A whole successful run: started, one tool step, the final answer. */
function streamedAnswer(response: typeof answer, tool = 'get_sales_for_dates') {
  return [
    { type: 'run_started', run_id: response.run_id },
    {
      type: 'step_started',
      run_id: response.run_id,
      step_id: 'step-1',
      tool,
      label: 'Reading recorded sales',
    },
    {
      type: 'step_finished',
      run_id: response.run_id,
      step_id: 'step-1',
      tool,
      status: 'done',
    },
    { type: 'answer', run_id: response.run_id, response },
  ];
}

function fulfillStream(route: Route, events: StreamEvent[]) {
  return route.fulfill({
    status: 200,
    contentType: 'application/x-ndjson',
    body: ndjson(events),
  });
}

const composer = (page: Page) =>
  page.getByRole('textbox', { name: 'Message JUTTI.AI' });

/** Desktop: the sidebar link; phones: the Chat tab. */
async function openAssistant(page: Page, isMobile: boolean) {
  if (isMobile)
    await page
      .getByRole('navigation', { name: 'Tabs' })
      .getByRole('link', { name: /^Chat/ })
      .click();
  else
    await page
      .getByRole('navigation', { name: 'Main' })
      .getByRole('link', { name: 'Ask JUTTI.AI', exact: true })
      .click();
  // The dashboard's side panel also has a "Message JUTTI.AI" box and stays on screen
  // while the Assistant route loads; wait for the Assistant's own Send button.
  await expect(page).toHaveURL(/\/assistant$/);
  await expect(
    page.getByRole('button', { name: 'Send question', exact: true }),
  ).toBeVisible();
}

async function ask(page: Page, text = question) {
  await composer(page).fill(text);
  await page
    .getByRole('button', { name: 'Send question', exact: true })
    .click();
}

/**
 * The answer is rendered twice on purpose: a screen-reader copy and an aria-hidden
 * copy that animates in word by word. Assert it reached the conversation.
 */
async function expectAnswer(page: Page, text: string | RegExp) {
  await expect(
    page.getByRole('region', { name: 'Conversation' }),
  ).toContainText(text);
}

/** Evidence lives in a side panel on desktop and behind "Show evidence" on phones. */
async function evidenceLink(page: Page, isMobile: boolean, name: RegExp) {
  if (isMobile)
    await page.getByRole('button', { name: 'Show evidence' }).click();
  return page.getByRole('link', { name });
}

test.use({ timezoneId: 'America/Los_Angeles' });

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(TODAY);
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
  await page.route(agentStream, async (route) => {
    expect(route.request().method()).toBe('POST');
    // First question of a new chat: no earlier turns.
    expect(route.request().postDataJSON()).toEqual({ question, history: [] });
    await fulfillStream(route, streamedAnswer(answer));
  });
  await page.goto('/dashboard/live');
  await chooseRestaurant(page, restaurant.name);
  await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();
  expect(
    backendReads.every(
      (url) =>
        url ===
        `${backend}/restaurants/1/dashboard/summary?start_date=2026-01-12&end_date=2026-01-16`,
    ),
  ).toBe(true);

  await openAssistant(page, isMobile);
  // The scope note (desktop history rail) names the restaurant the dashboard selected.
  if (!isMobile)
    await expect(
      page.getByRole('note', { name: 'Assistant restaurant scope' }),
    ).toContainText('Synthetic verification restaurant (#1)');
  await ask(page);
  await expectAnswer(page, answer.answer);
  // No demo forecast numbers and no approval card for a plain sales answer.
  await expect(
    page.getByText('218 expected orders', { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole('button', { name: 'Approve', exact: true }),
  ).toHaveCount(0);
  await expectNoA11yViolations(page);

  const revenue = await evidenceLink(
    page,
    isMobile,
    /Sales revenue · Jan 12–16/,
  );
  await expect(revenue).toHaveAttribute('href', '/dashboard/live');
  await revenue.click();
  await expect(page).toHaveURL(/\/dashboard\/live$/);
  await expect(restaurantChoice(page, restaurant.name)).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();
  // The demo dashboard is still sample data.
  await page.goto('/dashboard/demo');
  await expect(
    page.getByText('$29,750', { exact: true }).first(),
  ).toBeVisible();
});

test('live agent steps render and stay with the answer', async ({ page }) => {
  await page.route(agentStream, (route) =>
    fulfillStream(route, streamedAnswer(answer)),
  );
  await page.goto('/assistant');
  await ask(page);
  await expectAnswer(page, answer.answer);
  // A finished answer keeps its steps behind a summary ("1 agent · 1 step · 0.4 s").
  const summary = page.getByRole('button', { name: /1 agent · 1 step/ });
  await expect(summary).toHaveAttribute('aria-expanded', 'false');
  await summary.click();
  const steps = page.getByRole('list', { name: 'Agent steps' });
  await expect(steps).toContainText('Reading recorded sales');
  await expect(steps).toContainText('get_sales_for_dates()');
});

test('a follow-up carries the earlier turn so the agent has context', async ({
  page,
}) => {
  const bodies: Array<{ question: string; history: unknown[] }> = [];
  await page.route(agentStream, (route) => {
    bodies.push(route.request().postDataJSON());
    return fulfillStream(route, streamedAnswer(answer));
  });
  await page.goto('/assistant');
  await ask(page);
  await expectAnswer(page, answer.answer);
  await ask(page, 'And the week before?');
  await expect.poll(() => bodies.length).toBe(2);
  expect(bodies[1]).toEqual({
    question: 'And the week before?',
    history: [{ question, answer: answer.answer }],
  });
});

test('unavailable backend yields dashboard error and an Assistant answer with no fabricated evidence', async ({
  page,
  isMobile,
}) => {
  await page.route(`${backend}/restaurants/1/dashboard/summary?**`, (route) =>
    route.fulfill({ status: 503, json: { detail: 'Unavailable' } }),
  );
  const unavailable = {
    ...answer,
    answer:
      'Sales data is unavailable: the sales service could not be reached.',
    evidence: [],
  };
  await page.route(agentStream, (route) =>
    fulfillStream(route, [
      { type: 'run_started', run_id: runId },
      {
        type: 'step_started',
        run_id: runId,
        step_id: 'step-1',
        tool: 'get_sales_for_dates',
        label: 'Reading recorded sales',
      },
      {
        type: 'step_finished',
        run_id: runId,
        step_id: 'step-1',
        tool: 'get_sales_for_dates',
        status: 'unavailable',
      },
      { type: 'answer', run_id: runId, response: unavailable },
    ]),
  );
  await page.goto('/dashboard/live');
  await chooseRestaurant(page, restaurant.name);
  await expect(page.getByRole('alert')).toContainText('503');
  await expect(page.getByText('USD 27.00', { exact: true })).toHaveCount(0);
  await openAssistant(page, isMobile);
  await ask(page);
  await expectAnswer(page, /Sales data is unavailable:/);
  // No evidence was returned, so none is shown.
  await expect(page.getByRole('link', { name: /Sales revenue/ })).toHaveCount(
    0,
  );
  await expect(page.getByRole('button', { name: /^Sources:/ })).toHaveCount(0);
});

test('agent offline, busy and unavailable preserve the question and can retry successfully', async ({
  page,
}) => {
  let attempts = 0;
  await page.route(agentStream, async (route) => {
    attempts++;
    if (attempts === 1) await route.abort('connectionrefused');
    else if (attempts < 4)
      await route.fulfill({
        status: attempts === 2 ? 429 : 503,
        json: { detail: 'private stack trace' },
      });
    else await fulfillStream(route, streamedAnswer(answer));
  });
  await page.goto('/assistant');
  await ask(page);
  for (const text of [
    'Unable to connect to the assistant',
    'busy (429)',
    'unavailable right now (503)',
  ]) {
    const alert = page.getByRole('alert');
    await expect(alert).toContainText(text);
    // Server details never reach the screen.
    await expect(alert).not.toContainText('private stack trace');
    await expect(alert).toContainText('Your question is preserved');
    await expect(composer(page)).toHaveValue(question);
    await page
      .getByRole('button', { name: 'Send question', exact: true })
      .click();
  }
  await expectAnswer(page, answer.answer);
});

test('stream errors, malformed events and dropped streams are reported, never answered', async ({
  page,
}) => {
  let attempts = 0;
  await page.route(agentStream, async (route) => {
    attempts++;
    if (attempts === 1)
      // The agent reports a failure as an `error` event.
      return fulfillStream(route, [
        { type: 'run_started', run_id: runId },
        {
          type: 'error',
          run_id: runId,
          detail: 'The assistant could not finish this request.',
        },
      ]);
    if (attempts === 2)
      // A line that breaks the contract.
      return route.fulfill({
        status: 200,
        contentType: 'application/x-ndjson',
        body: '{"type":"answer","run_id":"x","response":{"answer":42}}\n',
      });
    if (attempts === 3)
      // The connection ends before an answer arrives.
      return fulfillStream(route, [{ type: 'run_started', run_id: runId }]);
    return fulfillStream(route, streamedAnswer(answer));
  });
  await page.goto('/assistant');
  await ask(page);
  for (const text of [
    'The assistant could not finish this request.',
    'does not match the agreed data format',
    'dropped before it answered',
  ]) {
    await expect(page.getByRole('alert')).toContainText(text);
    await expect(composer(page)).toHaveValue(question);
    await expect(page.getByRole('link', { name: /Sales revenue/ })).toHaveCount(
      0,
    );
    await page
      .getByRole('button', { name: 'Send question', exact: true })
      .click();
  }
  await expectAnswer(page, answer.answer);
});

test('dashboard and Assistant enforce independent deadlines and allow explicit retry', async ({
  page,
  isMobile,
}) => {
  await page.clock.install({ time: TODAY });
  let backendRecovered = false;
  let summaryAttempts = 0;
  await page.route(`${backend}/restaurants/1/dashboard/summary?**`, (route) => {
    summaryAttempts++;
    if (backendRecovered) return route.fulfill({ json: summary });
    // Hold reads (including StrictMode's replay) until the 15-second deadline.
  });
  let agentAttempts = 0;
  await page.route(agentStream, (route) => {
    agentAttempts++;
    // The first question hangs until the 90-second agent deadline.
    if (agentAttempts > 1) return fulfillStream(route, streamedAnswer(answer));
  });
  await page.goto('/dashboard/live');
  await chooseRestaurant(page, restaurant.name);
  await expect.poll(() => summaryAttempts).toBeGreaterThanOrEqual(1);
  await page.clock.fastForward(15_001);
  await expect(page.getByRole('alert')).toContainText('timed out');
  backendRecovered = true;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('USD 27.00', { exact: true })).toBeVisible();

  await openAssistant(page, isMobile);
  await ask(page);
  await expect.poll(() => agentAttempts).toBe(1);
  // The dashboard's 15-second deadline does not apply to the agent.
  await page.clock.fastForward(15_001);
  await expect(page.getByRole('alert')).toHaveCount(0);
  await page.clock.fastForward(75_000);
  await expect(page.getByRole('alert')).toContainText('90 seconds');
  await expect(composer(page)).toHaveValue(question);
  await page
    .getByRole('button', { name: 'Send question', exact: true })
    .click();
  await expectAnswer(page, answer.answer);
});

test('cancelling a suggested question preserves it and does not invent evidence', async ({
  page,
}) => {
  await page.route(agentStream, () => {});
  await page.goto('/assistant');
  await page
    .getByRole('region', { name: 'Try asking' })
    .getByRole('button', { name: /What were completed sales yesterday\?/ })
    .click();
  await page
    .getByRole('button', { name: 'Cancel request', exact: true })
    .click();
  await expect(page.getByRole('alert')).toContainText('cancelled');
  await expect(composer(page)).toHaveValue(
    'What were completed sales yesterday?',
  );
  await expect(
    page.getByRole('button', { name: 'Send question', exact: true }),
  ).toBeEnabled();
  await expect(page.getByRole('link', { name: /Sales revenue/ })).toHaveCount(
    0,
  );
});

test('stock evidence opens live inventory and retains the selected restaurant', async ({
  page,
  isMobile,
}) => {
  const reads: string[] = [];
  await page.route(`${backend}/restaurants/1/dashboard/summary?**`, (route) =>
    route.fulfill({ json: summary }),
  );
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
  const stock = {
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
  };
  await page.route(agentStream, (route) =>
    fulfillStream(route, streamedAnswer(stock, 'get_stock_levels')),
  );
  await page.goto('/dashboard/live');
  await chooseRestaurant(page, restaurant.name);
  await openAssistant(page, isMobile);
  await ask(page, 'How much rice is on hand?');
  await expectAnswer(page, 'Rice on hand is 5,000 grams.');
  await settleAnimations(page);
  const stockLink = await evidenceLink(page, isMobile, /Rice · on hand/);
  await expect(stockLink).toHaveAttribute('href', '/inventory/live');
  await stockLink.click();
  await expect(page).toHaveURL(/\/inventory\/live$/);
  await expect(restaurantChoice(page, restaurant.name)).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  const items = page
    .getByRole('table', { name: 'Ingredients' })
    .or(page.getByRole('list', { name: 'Ingredients' }))
    .filter({ visible: true });
  await expect(items).toContainText('5000.00 grams');
  await expect(page.getByText('Mozzarella', { exact: true })).toHaveCount(0);
  expect(reads).toContain(`${backend}/restaurants/1/inventory`);
  expect(reads).toContain(`${backend}/restaurants/1/ingredients`);
});
