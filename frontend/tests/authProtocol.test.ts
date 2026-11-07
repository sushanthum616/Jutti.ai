import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest';
import { exportJWK, generateKeyPair, SignJWT } from 'jose';

const issuer = 'https://cognito-idp.us-west-1.amazonaws.com/us-west-1_TestPool';
const domain = 'https://test.auth.us-west-1.amazoncognito.com';
const redirectUri = 'http://127.0.0.1:5173/auth/callback';
const apiBase = 'http://127.0.0.1:8000/api/v1';
const account = {
  user: { id: 1, name: 'Verified manager', role: 'manager' },
  restaurant: {
    id: 7,
    name: 'Test restaurant',
    currency: 'USD',
    timezone: 'UTC',
  },
};
let auth: typeof import('../src/features/auth/session');
let request: URL;
let identity: string;
let key: Awaited<ReturnType<typeof generateKeyPair>>;
let forgedKey: typeof key;
let jwk: Awaited<ReturnType<typeof exportJWK>>;
const assign = vi.fn();
const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    headers: { 'Content-Type': 'application/json' },
  });
const fetchMock = vi.fn(async (...[input]: [string | URL, RequestInit?]) => {
  switch (String(input)) {
    case domain + '/oauth2/token':
      return json({
        access_token: 'access.token',
        id_token: identity,
        token_type: 'Bearer',
        expires_in: 300,
      });
    case issuer + '/.well-known/jwks.json':
      return json({
        keys: [{ ...jwk, kid: 'test-key', alg: 'RS256', use: 'sig' }],
      });
    case apiBase + '/auth/me':
      return json(account);
    default:
      throw new Error('Unexpected simulated request');
  }
});
const calledMe = () =>
  fetchMock.mock.calls.some(([url]) => String(url) === apiBase + '/auth/me');

async function token(
  overrides: Record<string, unknown> = {},
  signingKey = key.privateKey,
) {
  return new SignJWT({
    token_use: 'id',
    nonce: request.searchParams.get('nonce'),
    ...overrides,
  })
    .setProtectedHeader({ alg: 'RS256', kid: 'test-key' })
    .setIssuer(issuer)
    .setAudience('publicclient')
    .setSubject('provider-subject')
    .setIssuedAt()
    .setExpirationTime('5m')
    .sign(signingKey);
}
async function begin() {
  await auth.startSignIn();
  request = new URL(assign.mock.lastCall![0]);
  identity = await token();
  return request;
}
function callback(state = request.searchParams.get('state')!) {
  return redirectUri + '?' + new URLSearchParams({ code: 'example', state });
}

beforeAll(async () => {
  [key, forgedKey] = await Promise.all([
    generateKeyPair('RS256'),
    generateKeyPair('RS256'),
  ]);
  jwk = await exportJWK(key.publicKey);
});
beforeEach(async () => {
  vi.resetModules();
  vi.clearAllMocks();
  sessionStorage.clear();
  vi.stubEnv('VITE_COGNITO_AUTHORITY', issuer);
  vi.stubEnv('VITE_COGNITO_DOMAIN', domain);
  vi.stubEnv('VITE_COGNITO_CLIENT_ID', 'publicclient');
  vi.stubEnv('VITE_API_BASE_URL', apiBase);
  vi.stubGlobal('window', {
    history: window.history,
    location: { origin: 'http://127.0.0.1:5173', assign, replace: vi.fn() },
  });
  vi.stubGlobal('fetch', fetchMock);
  auth = await import('../src/features/auth/session');
  await begin();
});
afterEach(() => {
  auth.clearSession();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

it('performs a PKCE exchange and cryptographically verifies identity before loading membership', async () => {
  expect(request.origin + request.pathname).toBe(domain + '/oauth2/authorize');
  expect(request.searchParams.get('response_type')).toBe('code');
  expect(request.searchParams.get('scope')).toBe('openid');
  expect(request.searchParams.get('redirect_uri')).toBe(redirectUri);
  expect(request.searchParams.get('nonce')).toMatch(/^[\w-]{16,128}$/);
  expect(request.searchParams.get('code_challenge_method')).toBe('S256');
  expect(request.searchParams.get('code_challenge')).toMatch(/^[\w-]{43}$/);
  await auth.completeSignIn(callback());
  expect(auth.getSession().account).toEqual(account);
  expect(auth.accountAccessToken()).toBe('access.token');
  const exchange = fetchMock.mock.calls.find(
    ([url]) => String(url) === domain + '/oauth2/token',
  );
  const params = new URLSearchParams(String(exchange?.[1]?.body));
  expect(params.get('code')).toBe('example');
  expect(params.get('redirect_uri')).toBe(redirectUri);
  const verifier = params.get('code_verifier');
  expect(verifier).toMatch(/^[\w.~-]{43,128}$/);
  const digest = await crypto.subtle.digest(
    'SHA-256',
    new TextEncoder().encode(verifier!),
  );
  expect(Buffer.from(digest).toString('base64url')).toBe(
    request.searchParams.get('code_challenge'),
  );
  expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
    domain + '/oauth2/token',
    issuer + '/.well-known/jwks.json',
    apiBase + '/auth/me',
  ]);
  expect(fetchMock).toHaveBeenCalledWith(
    apiBase + '/auth/me',
    expect.objectContaining({
      headers: { Authorization: 'Bearer access.token' },
      credentials: 'omit',
    }),
  );
  expect(sessionStorage.length).toBe(0);
});

it('rejects unmatched state before exchange while leaving the valid transaction usable', async () => {
  await expect(auth.completeSignIn(callback('wrong'))).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
  await expect(auth.completeSignIn(callback())).resolves.toEqual(account);
});

it('does not erase a newer transaction when an older redirect arrives', async () => {
  const old = callback();
  await begin();
  const current = callback();
  expect(current).not.toBe(old);
  await expect(auth.completeSignIn(old)).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
  await expect(auth.completeSignIn(current)).resolves.toEqual(account);
});

it('rejects redirect state after five minutes before token exchange', async () => {
  const slot = 'restropilot.cognito.pending.v1';
  const raw = sessionStorage.getItem(slot);
  expect(raw).not.toBeNull();
  const saved = JSON.parse(raw!) as { createdAt: number };
  saved.createdAt -= 5 * 60_000 + 1;
  sessionStorage.setItem(slot, JSON.stringify(saved));
  await expect(auth.completeSignIn(callback())).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
  expect(sessionStorage.length).toBe(0);
});

it('rejects a nonce mismatch before account lookup', async () => {
  identity = await token({ nonce: 'wrong' });
  await expect(auth.completeSignIn(callback())).rejects.toThrow();
  expect(calledMe()).toBe(false);
});

it('rejects a forged signature before account lookup', async () => {
  identity = await token({}, forgedKey.privateKey);
  await expect(auth.completeSignIn(callback())).rejects.toThrow();
  expect(calledMe()).toBe(false);
  expect(auth.getSession().account).toBeNull();
});

it('consumes denied provider callbacks without leaking details', async () => {
  const denied =
    redirectUri +
    '?' +
    new URLSearchParams({
      error: 'access_denied',
      error_description: 'private',
      state: request.searchParams.get('state')!,
    });
  await expect(auth.completeSignIn(denied)).rejects.not.toThrow('private');
  expect(sessionStorage.length).toBe(0);
  expect(fetchMock).not.toHaveBeenCalled();
  await expect(auth.completeSignIn(callback())).rejects.toThrow();
});

it('completes across a module reload once and rejects replay on a later load', async () => {
  const url = callback();
  expect(sessionStorage.length).toBe(1);
  vi.resetModules();
  auth = await import('../src/features/auth/session');
  await expect(auth.completeSignIn(url)).resolves.toEqual(account);
  expect(sessionStorage.length).toBe(0);
  auth.clearSession();
  vi.resetModules();
  auth = await import('../src/features/auth/session');
  expect(auth.getSession().account).toBeNull();
  fetchMock.mockClear();
  await expect(auth.completeSignIn(url)).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
  expect(auth.getSession().account).toBeNull();
});

it('rejects callback replay in the same runtime without replacing the current account', async () => {
  const url = callback();
  await auth.completeSignIn(url);
  fetchMock.mockClear();
  await expect(auth.completeSignIn(url)).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
  expect(auth.getSession().account).toEqual(account);
  expect(auth.accountAccessToken()).toBe('access.token');
});

it('explicitly clears persisted sign-in state on a fresh page before callback', async () => {
  const url = callback();
  expect(sessionStorage.length).toBe(1);
  vi.resetModules();
  auth = await import('../src/features/auth/session');
  auth.clearSession();
  expect(sessionStorage.length).toBe(0);
  await expect(auth.completeSignIn(url)).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
});

it('requires a new sign-in after cancellation fails, even when storage recovers', async () => {
  const url = callback();
  const slot = sessionStorage.key(0);
  expect(slot).not.toBeNull();
  const originalRemove = Storage.prototype.removeItem;
  const remove = vi
    .spyOn(Storage.prototype, 'removeItem')
    .mockImplementation(function (this: Storage, key: string) {
      if (key === slot)
        throw new DOMException('Storage blocked', 'SecurityError');
      originalRemove.call(this, key);
    });
  try {
    expect(() => auth.clearSession()).not.toThrow();
    expect(sessionStorage.getItem(slot!)).not.toBeNull();
  } finally {
    remove.mockRestore();
  }
  await expect(auth.completeSignIn(url)).rejects.toThrow();
  expect(fetchMock).not.toHaveBeenCalled();
  await begin();
  await expect(auth.completeSignIn(callback())).resolves.toEqual(account);
});
