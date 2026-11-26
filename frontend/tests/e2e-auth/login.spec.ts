import { test, expect } from '@playwright/test';
import { assessment, history } from '../reportFixtures';
import { generateKeyPair, exportJWK, SignJWT } from 'jose';
import { submitButton } from '../e2e/support/a11y';
const issuer = 'https://cognito-idp.us-west-1.amazonaws.com/us-west-1_TestPool';
const domain = 'https://restropilot-test.auth.us-west-1.amazoncognito.com';
test.beforeEach(async ({ page }) => {
  // Only the local Vite application may reach the network. More-specific routes
  // below fulfill every simulated provider/backend response.
  await page.route('**/*', (route) =>
    new URL(route.request().url()).origin === 'http://127.0.0.1:5173'
      ? route.continue()
      : route.abort(),
  );
});
for (const outcome of [
  'success',
  'denied',
  'reload',
  'history',
  'differentRestaurant',
] as const) {
  const denied = outcome === 'denied';
  const restaurantId = outcome === 'differentRestaurant' ? 42 : 7;
  test(`simulated provider callback ${denied ? 'denies membership' : outcome === 'reload' ? 'requires sign-in after reload' : outcome === 'history' ? 'paginates authenticated history and clears it on sign-out' : outcome === 'differentRestaurant' ? 'rejects mismatched report and retries for the signed-in restaurant' : 'renders membership and signs out'}`, async ({
    page,
    isMobile,
  }) => {
    const key = await generateKeyPair('RS256');
    const jwk = await exportJWK(key.publicKey);
    let nonce = '';
    let exchangeBody = '';
    let exchanges = 0;
    let accountReads = 0;
    await page.route(`${domain}/oauth2/authorize**`, (route) =>
      route.fulfill({
        contentType: 'text/html',
        body: '<h1>Simulated identity provider</h1>',
      }),
    );
    await page.route(`${domain}/logout**`, (route) =>
      route.fulfill({
        contentType: 'text/html',
        body: '<h1>Simulated provider logout</h1>',
      }),
    );
    await page.route(`${domain}/oauth2/token`, async (route) => {
      ++exchanges;
      exchangeBody = route.request().postData() ?? '';
      const jwt = await new SignJWT({ nonce, token_use: 'id' })
        .setProtectedHeader({ alg: 'RS256', kid: 'test-key' })
        .setIssuer(issuer)
        .setAudience('testclient')
        .setSubject('test-user')
        .setIssuedAt()
        .setExpirationTime('5m')
        .sign(key.privateKey);
      await route.fulfill({
        json: {
          access_token: 'fake.access.token',
          id_token: jwt,
          token_type: 'Bearer',
          expires_in: 300,
        },
      });
    });
    await page.route(`${issuer}/.well-known/jwks.json`, (route) =>
      route.fulfill({
        json: { keys: [{ ...jwk, kid: 'test-key', alg: 'RS256', use: 'sig' }] },
      }),
    );
    await page.route('**/api/v1/auth/me', async (route) => {
      ++accountReads;
      expect(route.request().headers().authorization).toBe(
        'Bearer fake.access.token',
      );
      await route.fulfill({
        status: denied ? 403 : 200,
        json: denied
          ? { detail: 'private diagnostic' }
          : {
              user: { id: 1, name: 'Samir test', role: 'manager' },
              restaurant: {
                id: restaurantId,
                name: 'Verified test restaurant',
                currency: 'USD',
                timezone: 'UTC',
              },
            },
      });
    });
    const stockReads: string[] = [];
    let reportId = 7;
    await page.route('**/restaurants/*/inventory/low-stock', async (route) => {
      stockReads.push(new URL(route.request().url()).pathname);
      expect(route.request().headers().authorization).toBe(
        'Bearer fake.access.token',
      );
      await route.fulfill({ json: { ...assessment, restaurant_id: reportId } });
    });
    await page.goto('/login');
    // The submit button; the card's "Log in | Sign up" switch has a "Log in" tab too.
    await submitButton(page.getByRole('form', { name: 'Log in' })).click();
    await expect(page).toHaveURL(/oauth2\/authorize/);
    const authorization = new URL(page.url());
    nonce = authorization.searchParams.get('nonce')!;
    expect(authorization.searchParams.get('code_challenge_method')).toBe(
      'S256',
    );
    await page.goto(
      `/auth/callback?code=test-code&state=${authorization.searchParams.get('state')}`,
    );
    if (denied) {
      await expect(page.getByRole('alert')).toContainText(
        'does not have restaurant access',
      );
      await expect(page.getByRole('alert')).not.toContainText('private');
      expect(new URL(page.url()).search).toBe('');
      expect(new URL(page.url()).hash).toBe('');
      expect(stockReads).toEqual([]);
      expect(exchanges).toBe(1);
      expect(accountReads).toBe(1);
    } else {
      await expect(
        page.getByRole('region', { name: 'Business' }),
      ).toContainText('Verified test restaurant');
      // The footer names real account data, never "demo".
      await expect(
        page.getByText('Signed-in account · Verified by your backend'),
      ).toBeVisible();
      if (outcome === 'differentRestaurant') {
        await expect(page.getByRole('alert')).toContainText(
          'agreed data format',
        );
        await expect(page.getByText('At or below threshold')).toHaveCount(0);
        reportId = restaurantId;
        await page.getByRole('button', { name: 'Try again' }).click();
      }
      await expect(page.getByText('At or below threshold')).toBeVisible();
      expect([...new Set(stockReads)]).toEqual([
        `/api/v1/restaurants/${restaurantId}/inventory/low-stock`,
      ]);
      expect(exchangeBody).toContain('code_verifier=');
      await expect(page).toHaveURL(/\/account$/);
      expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
      expect(exchanges).toBe(1);
      expect(accountReads).toBe(1);
      if (outcome === 'reload') {
        await page.reload();
        await expect(
          page.getByText(
            'Please sign in to verify your restaurant membership.',
            { exact: false },
          ),
        ).toBeVisible();
        expect(exchanges).toBe(1);
        expect(accountReads).toBe(1);
        return;
      }
      const historyReads: string[] = [];
      let readsBeforeLogout = 0;
      if (outcome === 'history') {
        page.on('request', (request) => {
          if (
            request.method() === 'GET' &&
            request.url().includes('/inventory/history?')
          ) {
            expect(request.headers().authorization).toBe(
              'Bearer fake.access.token',
            );
            historyReads.push(request.url());
          }
        });
        await page.route('**/ingredients/3/inventory/history?**', (r) =>
          r.fulfill({
            json: r.request().url().includes('before_movement_id')
              ? history
              : {
                  ...history,
                  reconciliation: {
                    ...history.reconciliation,
                    movement_count: 52,
                  },
                  movements: Array.from({ length: 50 }, (_, i) => ({
                    ...history.movements[0],
                    movement_id: 52 - i,
                    operation_id: 52 - i,
                  })),
                  next_before_movement_id: 3,
                },
          }),
        );
        await page
          .getByRole('link', { name: 'Open inventory reports' })
          .click();
        // Desktop row button "Inspect ingredient #3, Rice"; phone row "Inspect Rice, …".
        await page
          .getByRole('button', { name: /^Inspect (ingredient #3, )?Rice/ })
          .filter({ visible: true })
          .click();
        await page.getByRole('button', { name: 'Older movements' }).click();
        await expect(
          page.getByText('Opening count', { exact: true }),
        ).toBeVisible();
        await expect(
          page.getByRole('button', { name: 'Older movements' }),
        ).toBeDisabled();
        expect([...new Set(historyReads)]).toEqual([
          'http://127.0.0.1:8000/api/v1/restaurants/7/ingredients/3/inventory/history?limit=50',
          'http://127.0.0.1:8000/api/v1/restaurants/7/ingredients/3/inventory/history?limit=50&before_movement_id=3',
        ]);
        readsBeforeLogout = historyReads.length;
        // In-app navigation keeps the session (a reload would require sign-in).
        if (isMobile) {
          if (await page.getByRole('dialog').count())
            await page.keyboard.press('Escape');
          await page
            .getByRole('navigation', { name: 'Tabs' })
            .getByRole('button', { name: 'More' })
            .click();
          await page
            .getByRole('dialog', { name: 'All pages' })
            .getByRole('link', { name: /Samir test|Verified test restaurant/ })
            .click();
        } else
          await page
            .getByRole('navigation', { name: 'Main' })
            .getByRole('link', { name: /^Account and team/ })
            .click();
        await expect(page).toHaveURL(/\/account$/);
      }
      await page.getByRole('button', { name: 'Sign out', exact: true }).click();
      await expect(page).toHaveURL(/\/logout\?/);
      if (outcome === 'history') {
        await page.goto('/inventory/reports');
        await expect(
          page.getByRole('link', { name: 'Go to sign in', exact: true }),
        ).toBeVisible();
        await expect(
          page.getByText('Opening count', { exact: true }),
        ).toHaveCount(0);
        expect(historyReads).toHaveLength(readsBeforeLogout);
      }
      await page.goto('/account');
      await expect(
        page.getByText('Please sign in to verify your restaurant membership.', {
          exact: false,
        }),
      ).toBeVisible();
      await expect(
        page.getByText('Not signed in · No account data shown'),
      ).toBeVisible();
    }
  });
}
test('invalid callback and signed-out protected report stay closed', async ({
  page,
}) => {
  await page.goto('/auth/callback?code=unknown&state=unknown');
  await expect(page.getByRole('alert')).toContainText('could not be completed');
  expect(new URL(page.url()).search).toBe('');
  await page.goto('/inventory/reports');
  await expect(
    page.getByRole('link', { name: 'Go to sign in', exact: true }),
  ).toHaveAttribute('href', '/login');
  // Signed out: no restaurant can be chosen, so no report can be opened. (Phones keep
  // the empty "Restaurant" row with a "Not signed in" chip.)
  await expect(
    page
      .getByRole('group', { name: 'Restaurant', exact: true })
      .getByRole('button'),
  ).toHaveCount(0);
});
