import { test, expect } from '@playwright/test';
import { generateKeyPair, exportJWK, SignJWT } from 'jose';
import { assessment } from '../reportFixtures';
const issuer = 'https://cognito-idp.us-west-1.amazonaws.com/us-west-1_TestPool';
const domain = 'https://restropilot-test.auth.us-west-1.amazoncognito.com';
const path = '**/api/v1/onboarding/restaurant-verification';
const pending = {
  request_id: '00000000-0000-4000-8000-000000000001',
  restaurant_name: 'Synthetic Cafe',
  restaurant_address: '1 Example Street',
  state: 'pending_review',
  version: 1,
  submitted_at: '2026-12-03T12:00:00Z',
  reviewed_at: null as string | null,
};
for (const initial of ['empty', 'rejected', 'uncertain', 'signout'] as const) {
  test(`applicant ${initial}: application and separate operational access`, async ({
    page,
  }) => {
    await page.route('**/*', (route) =>
      new URL(route.request().url()).origin === 'http://127.0.0.1:5173'
        ? route.continue()
        : route.abort(),
    );
    const keys = await generateKeyPair('RS256');
    const jwk = await exportJWK(keys.publicKey);
    let nonce = '';
    let granted = false;
    let posts = 0;
    let originalPost = '';
    let releaseStatus: (() => void) | undefined;
    let stockReads = 0;
    let status: typeof pending | null =
      initial !== 'rejected'
        ? null
        : {
            ...pending,
            state: 'rejected',
            version: 2,
            reviewed_at: pending.submitted_at,
          };
    await page.route(`${domain}/oauth2/authorize**`, (route) =>
      route.fulfill({
        contentType: 'text/html',
        body: '<h1>Test identity provider</h1>',
      }),
    );
    await page.route(`${issuer}/.well-known/jwks.json`, (route) =>
      route.fulfill({
        json: { keys: [{ ...jwk, kid: 'key', alg: 'RS256', use: 'sig' }] },
      }),
    );
    await page.route(`${domain}/oauth2/token`, async (route) => {
      const idToken = await new SignJWT({ nonce, token_use: 'id' })
        .setProtectedHeader({ alg: 'RS256', kid: 'key' })
        .setIssuer(issuer)
        .setAudience('testclient')
        .setSubject('synthetic-applicant')
        .setIssuedAt()
        .setExpirationTime('5m')
        .sign(keys.privateKey);
      await route.fulfill({
        json: {
          access_token: 'synthetic.access.token',
          id_token: idToken,
          token_type: 'Bearer',
          expires_in: 300,
        },
      });
    });
    await page.route('**/api/v1/auth/me', (route) =>
      route.fulfill({
        status: granted ? 200 : 403,
        json: granted
          ? {
              user: { id: 1, name: 'Synthetic Manager', role: 'manager' },
              restaurant: {
                id: 7,
                name: 'Synthetic Cafe',
                currency: 'USD',
                timezone: 'UTC',
              },
            }
          : { detail: 'Access denied.' },
      }),
    );
    await page.route(`${domain}/logout**`, (route) =>
      route.fulfill({
        contentType: 'text/html',
        body: '<h1>Signed out at test provider</h1>',
      }),
    );
    await page.route(path, async (route) => {
      expect(route.request().headers().authorization).toBe(
        'Bearer synthetic.access.token',
      );
      if (route.request().method() === 'POST') {
        ++posts;
        const encoded = route.request().postData() ?? '';
        if (originalPost) expect(encoded).toBe(originalPost);
        else originalPost = encoded;
        if (initial === 'uncertain' && posts === 1) {
          await route.abort();
          return;
        }
        const input = route.request().postDataJSON() as Record<string, string>;
        expect(Object.keys(input).sort()).toEqual(
          [
            'command_ref',
            'restaurant_name',
            'restaurant_address',
            'contact_name',
            'contact_email',
            'relationship',
          ].sort(),
        );
        status = { ...pending };
        await route.fulfill({
          status: 201,
          json: {
            request_id: pending.request_id,
            command_ref: input.command_ref,
            submitted_at: pending.submitted_at,
            status_at_submission: 'pending_review',
          },
        });
      } else {
        if (initial === 'signout')
          await new Promise<void>((resolve) => {
            releaseStatus = resolve;
          });
        await route.fulfill({
          status: status ? 200 : 404,
          json: status || { detail: 'Verification request not found.' },
        });
      }
    });
    await page.route('**/restaurants/*/inventory/low-stock', async (route) => {
      ++stockReads;
      expect(granted).toBe(true);
      await route.fulfill({ json: { ...assessment, restaurant_id: 7 } });
    });
    await page.goto('/login');
    await page
      .getByRole('button', { name: 'Continue to secure sign-in' })
      .click();
    await expect(page).toHaveURL(/oauth2\/authorize/);
    const url = new URL(page.url());
    nonce = url.searchParams.get('nonce')!;
    await page.goto(
      '/auth/callback?code=synthetic&state=' + url.searchParams.get('state'),
    );
    await expect(page).toHaveURL(/\/onboarding$/);
    expect(new URL(page.url()).search).toBe('');
    const card = await page.locator('.jt-onboard__card').boundingBox();
    expect(card).not.toBeNull();
    expect(card!.x).toBeGreaterThanOrEqual(8);
    expect(card!.x + card!.width).toBeLessThanOrEqual(
      page.viewportSize()!.width - 8,
    );
    if (initial === 'signout') {
      await page.getByRole('button', { name: 'Sign out', exact: true }).click();
      await expect(page).toHaveURL(/\/logout\?/);
      releaseStatus?.();
      await page.goto('/onboarding');
      await expect(
        page.getByRole('link', { name: 'Go to sign in' }),
      ).toBeVisible();
      await expect(page.getByText('Synthetic Cafe')).toHaveCount(0);
      expect(stockReads).toBe(0);
      return;
    }
    if (initial === 'rejected') {
      await expect(
        page.getByRole('heading', { name: /not approved/ }),
      ).toBeVisible();
      await expect(page.getByRole('form')).toHaveCount(0);
      expect(posts).toBe(0);
      expect(stockReads).toBe(0);
      return;
    }
    for (const target of [
      '/account',
      '/inventory/reports',
      '/assistant',
      '/account-demo',
    ]) {
      await page.evaluate((target) => {
        window.history.pushState(null, '', target);
        window.dispatchEvent(new PopStateEvent('popstate'));
      }, target);
      await expect(page).toHaveURL(/\/onboarding$/);
    }
    await page
      .getByLabel('Restaurant name', { exact: true })
      .fill('Synthetic Cafe');
    await page.getByLabel('Restaurant address').fill('1 Example Street');
    await page.getByLabel('Your name').fill('Synthetic Applicant');
    await page.getByLabel('Contact email').fill('applicant@example.test');
    await page
      .getByLabel('Your relationship to the restaurant')
      .fill('Authorized manager');
    await page.getByRole('button', { name: 'Submit for review' }).click();
    if (initial === 'uncertain') {
      await expect(page.getByRole('alert')).toContainText('confirm');
      await expect(
        page.getByLabel('Restaurant name', { exact: true }),
      ).toBeDisabled();
      await page
        .getByRole('button', { name: 'Retry the same application' })
        .click();
    }
    await expect(
      page.getByRole('heading', { name: /being reviewed/ }),
    ).toBeVisible();
    expect(posts).toBe(initial === 'uncertain' ? 2 : 1);
    expect(stockReads).toBe(0);
    status = {
      ...pending,
      state: 'verified_pending_provisioning',
      version: 2,
      reviewed_at: pending.submitted_at,
    };
    await page
      .getByRole('button', { name: 'Check application status' })
      .click();
    await expect(
      page.getByRole('heading', { name: /Access setup is next/ }),
    ).toBeVisible();
    await page.getByRole('button', { name: 'Check restaurant access' }).click();
    await expect(page.getByText(/access is not active yet/)).toBeVisible();
    expect(stockReads).toBe(0);
    await page.screenshot({
      path: test.info().outputPath('applicant-reviewed.png'),
      fullPage: true,
    });
    granted = true;
    await page.getByRole('button', { name: 'Check restaurant access' }).click();
    await expect(page).toHaveURL(/\/account$/);
    await expect(page.getByRole('region', { name: 'Business' })).toContainText(
      'Synthetic Cafe',
    );
    await expect(page.getByText('At or below threshold')).toBeVisible();
    expect(stockReads).toBeGreaterThan(0);
    expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
  });
}
test('registration opens the real configured provider signup path with PKCE', async ({
  page,
}) => {
  await page.route('**/*', (route) =>
    new URL(route.request().url()).origin === 'http://127.0.0.1:5173'
      ? route.continue()
      : route.abort(),
  );
  await page.route(`${domain}/signup**`, (route) =>
    route.fulfill({
      contentType: 'text/html',
      body: '<h1>Test signup destination</h1>',
    }),
  );
  await page.goto('/login');
  await page
    .getByRole('link', { name: 'Sign up for restaurant access' })
    .click();
  await expect(page).toHaveURL(/\/register$/);
  await expect(page.locator('input[type=password]')).toHaveCount(0);
  await page.getByRole('button', { name: 'Create a secure login' }).click();
  await expect(page).toHaveURL(/\/signup\?/);
  const url = new URL(page.url());
  expect(url.searchParams.get('code_challenge_method')).toBe('S256');
  expect(url.searchParams.get('state')).toBeTruthy();
  expect(url.searchParams.get('redirect_uri')).toBe(
    'http://127.0.0.1:5173/auth/callback',
  );
});
