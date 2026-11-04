import { beforeEach, afterEach, describe, it, expect, vi } from 'vitest';
const mocks = vi.hoisted(() => ({
  process: vi.fn(),
  create: vi.fn(),
  me: vi.fn(),
  verify: vi.fn(),
  settings: vi.fn(),
}));
vi.mock('oidc-client-ts', () => ({
  OidcClient: class {
    constructor(settings: unknown) {
      mocks.settings(settings);
    }
    processSigninResponse = mocks.process;
    createSigninRequest = mocks.create;
  },
}));
vi.mock('jose', () => ({
  createRemoteJWKSet: vi.fn(),
  jwtVerify: mocks.verify,
}));
vi.mock('../src/features/auth/currentUserApi', async (importOriginal) => ({
  ...(await importOriginal<
    typeof import('../src/features/auth/currentUserApi')
  >()),
  getCurrentUser: mocks.me,
}));
const account = {
  user: { id: 1, name: 'Samir', role: 'manager' },
  restaurant: {
    id: 7,
    name: 'Test restaurant',
    currency: 'USD',
    timezone: 'UTC',
  },
};
let session: typeof import('../src/features/auth/session');
const storage = new Map<string, string>();
const assign = vi.fn(),
  replace = vi.fn();
beforeEach(async () => {
  vi.resetModules();
  vi.clearAllMocks();
  vi.useFakeTimers();
  storage.clear();
  vi.stubGlobal('sessionStorage', {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
  });
  vi.stubGlobal('window', {
    history: window.history,
    location: {
      origin: 'http://127.0.0.1:5173',
      href: 'http://127.0.0.1:5173/auth/callback?code=example&state=example',
      assign,
      replace,
    },
  });
  vi.stubEnv(
    'VITE_COGNITO_AUTHORITY',
    'https://cognito-idp.us-west-1.amazonaws.com/test',
  );
  vi.stubEnv(
    'VITE_COGNITO_DOMAIN',
    'https://test.auth.us-west-1.amazoncognito.com',
  );
  vi.stubEnv('VITE_COGNITO_CLIENT_ID', 'publicclient');
  mocks.process.mockResolvedValue({
    access_token: 'access.token',
    id_token: 'identity.token',
    expires_at: Date.now() / 1000 + 60,
  });
  mocks.verify.mockResolvedValue({ payload: { token_use: 'id' } });
  mocks.me.mockResolvedValue(account);
  mocks.create.mockResolvedValue({
    url: 'https://test.auth.us-west-1.amazoncognito.com/oauth2/authorize',
  });
  session = await import('../src/features/auth/session');
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});
describe('account session, mocked provider and backend', () => {
  it('uses code/PKCE, minimal scope and approved callback', async () => {
    await session.startSignIn();
    expect(mocks.settings).toHaveBeenCalledWith(
      expect.objectContaining({
        response_type: 'code',
        disablePKCE: false,
        scope: 'openid',
        redirect_uri: 'http://127.0.0.1:5173/auth/callback',
      }),
    );
    expect(mocks.create).toHaveBeenCalledWith({ nonce: expect.any(String) });
    expect(assign).toHaveBeenCalled();
  });
  it('establishes membership only from /me using the access token', async () => {
    await session.completeSignIn();
    expect(mocks.me).toHaveBeenCalledWith(
      'access.token',
      expect.any(AbortSignal),
    );
    expect(session.getSession().account).toEqual(account);
    expect(session.accountAccessToken()).toBe('access.token');
    expect(storage.size).toBe(0);
    expect(mocks.verify).toHaveBeenCalledWith(
      'identity.token',
      undefined,
      expect.objectContaining({
        audience: 'publicclient',
        algorithms: ['RS256'],
        requiredClaims: ['exp', 'iat', 'sub', 'nonce'],
      }),
    );
  });
  it('deduplicates StrictMode callbacks', async () => {
    await Promise.all([session.completeSignIn(), session.completeSignIn()]);
    expect(mocks.process).toHaveBeenCalledTimes(1);
    expect(mocks.me).toHaveBeenCalledTimes(1);
  });
  it.each([
    'state mismatch',
    'PKCE rejection',
    'nonce mismatch',
    'provider cancellation',
  ])('fails closed on %s', async (message) => {
    mocks.process.mockRejectedValue(new Error(message));
    await expect(session.completeSignIn()).rejects.toThrow(
      'could not be completed',
    );
    expect(mocks.me).not.toHaveBeenCalled();
    expect(session.getSession().account).toBeNull();
    expect(storage.size).toBe(0);
  });
  it('rejects signature/issuer/audience/expiry verification failures', async () => {
    mocks.verify.mockRejectedValue(new Error('invalid JWT'));
    await expect(session.completeSignIn()).rejects.toThrow();
    expect(mocks.me).not.toHaveBeenCalled();
  });
  it('rejects wrong token use', async () => {
    mocks.verify.mockResolvedValue({ payload: { token_use: 'access' } });
    await expect(session.completeSignIn()).rejects.toThrow();
    expect(mocks.me).not.toHaveBeenCalled();
  });
  it('does not authorize after denied membership', async () => {
    mocks.me.mockRejectedValue(new Error('403 private detail'));
    await expect(session.completeSignIn()).rejects.not.toThrow(
      'private detail',
    );
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
  });
  it('expires credentials and clears the workspace', async () => {
    await session.completeSignIn();
    await vi.advanceTimersByTimeAsync(61000);
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
    expect(replace).toHaveBeenCalledWith('/login');
  });
  it('ignores a callback completed after logout', async () => {
    let resolve!: (value: unknown) => void;
    mocks.me.mockImplementation(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    const result = session.completeSignIn();
    await vi.advanceTimersByTimeAsync(0);
    session.clearSession();
    resolve(account);
    await expect(result).rejects.toThrow();
    expect(session.getSession().account).toBeNull();
  });
  it('logout clears state before provider navigation', async () => {
    await session.completeSignIn();
    session.signOut();
    expect(session.getSession().account).toBeNull();
    expect(storage.size).toBe(0);
    expect(replace).toHaveBeenCalledWith(
      expect.stringContaining('/logout?client_id=publicclient&logout_uri='),
    );
  });
  it('does not restore tokens after module reload', async () => {
    await session.completeSignIn();
    vi.resetModules();
    const fresh = await import('../src/features/auth/session');
    expect(fresh.getSession().account).toBeNull();
  });
  it('rejects missing config and unapproved origins', () => {
    Object.defineProperty(window.location, 'origin', {
      value: 'http://localhost:5173',
      configurable: true,
    });
    expect(session.authSettings()).toBeNull();
  });
  it('bounds and consumes redirect state', async () => {
    await session.transactionStore.set('one', 'verifier');
    expect(await session.transactionStore.remove('one')).toBe('verifier');
    expect(await session.transactionStore.remove('one')).toBeNull();
    await session.transactionStore.set('two', 'verifier');
    await vi.advanceTimersByTimeAsync(600001);
    expect(await session.transactionStore.get('two')).toBeNull();
    expect(storage.size).toBe(0);
  });
  it('rejects oversized transaction storage', async () => {
    await expect(
      session.transactionStore.set('one', 'x'.repeat(24001)),
    ).rejects.toThrow();
  });
});
