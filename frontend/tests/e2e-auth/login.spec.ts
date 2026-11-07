import { test, expect } from '@playwright/test';
import { generateKeyPair, exportJWK, SignJWT } from 'jose';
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
for (const outcome of ['success', 'denied', 'reload'] as const) {
  const denied = outcome === 'denied';
  test(`simulated provider callback ${denied ? 'denies membership' : outcome === 'reload' ? 'requires sign-in after reload' : 'renders membership and signs out'}`, async ({
    page,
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
                id: 7,
                name: 'Verified test restaurant',
                currency: 'USD',
                timezone: 'UTC',
              },
            },
      });
    });
    await page.goto('/login');
    await page.getByRole('button', { name: 'Continue to sign in' }).click();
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
      expect(exchanges).toBe(1);
      expect(accountReads).toBe(1);
    } else {
      await expect(
        page.getByRole('heading', { name: 'Verified test restaurant' }),
      ).toBeVisible();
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
      await page.getByRole('button', { name: 'Sign out', exact: true }).click();
      await expect(page).toHaveURL(/\/logout\?/);
      await page.goto('/account');
      await expect(
        page.getByText('Please sign in to verify your restaurant membership.', {
          exact: false,
        }),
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
    page.getByRole('link', { name: 'sign in', exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole('combobox', { name: 'Restaurant', exact: true }),
  ).toHaveCount(0);
});
