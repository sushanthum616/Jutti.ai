import { beforeEach, afterEach, it, expect, vi } from 'vitest';
import { generateKeyPair, exportJWK, SignJWT } from 'jose';
let auth: typeof import('../src/features/auth/session');
const issuer = 'https://cognito-idp.us-west-1.amazonaws.com/test';
const domain = 'https://test.auth.us-west-1.amazoncognito.com';
let request: URL;
let identity: string;
let fetchMock: ReturnType<typeof vi.fn>;
let key: Awaited<ReturnType<typeof generateKeyPair>>;
async function token(overrides: Record<string, unknown> = {}) {
  return new SignJWT({ token_use: 'id', nonce: 'testnonce', ...overrides })
    .setProtectedHeader({ alg: 'RS256', kid: 'test-key' })
    .setIssuer(issuer)
    .setAudience('publicclient')
    .setSubject('provider-subject')
    .setIssuedAt()
    .setExpirationTime('5m')
    .sign(key.privateKey);
}
beforeEach(async () => {
  vi.resetModules();
  sessionStorage.clear();
  vi.stubEnv('VITE_COGNITO_AUTHORITY', issuer);
  vi.stubEnv('VITE_COGNITO_DOMAIN', domain);
  vi.stubEnv('VITE_COGNITO_CLIENT_ID', 'publicclient');
  vi.stubEnv('VITE_API_BASE_URL', 'http://127.0.0.1:8000/api/v1');
  vi.stubGlobal('window', {
    history: window.history,
    location: { origin: 'http://127.0.0.1:5173', replace: vi.fn() },
  });
  key = await generateKeyPair('RS256');
  const jwk = await exportJWK(key.publicKey);
  identity = await token();
  fetchMock = vi.fn(async (url: string | URL) => {
    if (String(url).endsWith('/oauth2/token'))
      return new Response(
        JSON.stringify({
          access_token: 'access.token',
          id_token: identity,
          token_type: 'Bearer',
          expires_in: 300,
        }),
        { headers: { 'Content-Type': 'application/json' } },
      );
    if (String(url).endsWith('/jwks.json'))
      return new Response(
        JSON.stringify({
          keys: [{ ...jwk, kid: 'test-key', alg: 'RS256', use: 'sig' }],
        }),
        { headers: { 'Content-Type': 'application/json' } },
      );
    if (String(url).endsWith('/auth/me'))
      return new Response(
        JSON.stringify({
          user: { id: 1, name: 'Verified manager', role: 'manager' },
          restaurant: {
            id: 7,
            name: 'Test restaurant',
            currency: 'USD',
            timezone: 'UTC',
          },
        }),
        { headers: { 'Content-Type': 'application/json' } },
      );
    throw new Error('Unexpected request');
  });
  vi.stubGlobal('fetch', fetchMock);
  auth = await import('../src/features/auth/session');
  request = new URL(
    (await auth.createAuthClient().createSigninRequest({ nonce: 'testnonce' }))
      .url,
  );
});
afterEach(() => {
  auth.clearSession();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});
function callback(state = request.searchParams.get('state')) {
  return `http://127.0.0.1:5173/auth/callback?code=example&state=${state}`;
}
it('performs a real library PKCE exchange and cryptographic identity verification with simulated services', async () => {
  expect(request.searchParams.get('code_challenge_method')).toBe('S256');
  expect(request.searchParams.get('code_challenge')).toMatch(/^[\w-]{43}$/);
  await auth.completeSignIn(callback());
  expect(auth.getSession().account?.restaurant.id).toBe(7);
  const exchange = fetchMock.mock.calls.find(([url]) =>
    String(url).endsWith('/oauth2/token'),
  )!;
  const options = (exchange as unknown as [string, RequestInit])[1];
  expect(String(options.body)).toContain('code_verifier=');
  expect(sessionStorage.length).toBe(0);
});
it('rejects an unmatched state before token exchange', async () => {
  await expect(auth.completeSignIn(callback('wrong'))).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
});
it('rejects expired redirect state before token exchange', async () => {
  const raw = JSON.parse(
    sessionStorage.getItem('restropilot.oidc.transaction')!,
  );
  raw.created -= 600001;
  sessionStorage.setItem('restropilot.oidc.transaction', JSON.stringify(raw));
  await expect(auth.completeSignIn(callback())).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
});
it('rejects a nonce mismatch before account lookup', async () => {
  identity = await token({ nonce: 'wrong' });
  await expect(auth.completeSignIn(callback())).rejects.toThrow();
  expect(
    fetchMock.mock.calls.some(([url]) => String(url).endsWith('/auth/me')),
  ).toBe(false);
});
it('rejects a forged signature before account lookup', async () => {
  const other = await generateKeyPair('RS256');
  identity = await new SignJWT({ token_use: 'id', nonce: 'testnonce' })
    .setProtectedHeader({ alg: 'RS256', kid: 'test-key' })
    .setIssuer(issuer)
    .setAudience('publicclient')
    .setSubject('subject')
    .setIssuedAt()
    .setExpirationTime('5m')
    .sign(other.privateKey);
  await expect(auth.completeSignIn(callback())).rejects.toThrow();
  expect(auth.getSession().account).toBeNull();
});
it('consumes denied provider callbacks without leaking details', async () => {
  await expect(
    auth.completeSignIn(
      `http://127.0.0.1:5173/auth/callback?error=access_denied&error_description=private&state=${request.searchParams.get('state')}`,
    ),
  ).rejects.not.toThrow('private');
  expect(sessionStorage.length).toBe(0);
});
it('rejects a replay after a fresh page load', async () => {
  const url = callback();
  await auth.completeSignIn(url);
  vi.resetModules();
  auth = await import('../src/features/auth/session');
  await expect(auth.completeSignIn(url)).rejects.toThrow();
  expect(auth.getSession().account).toBeNull();
});

it('rejects callback replay in the same runtime', async () => {
  const url = callback();
  await auth.completeSignIn(url);
  await expect(auth.completeSignIn(url)).rejects.toThrow();
});
