import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  construct: vi.fn(),
  begin: vi.fn(),
  complete: vi.fn(),
  cancel: vi.fn(),
  me: vi.fn(),
}));
vi.mock('../src/features/auth/cognitoProtocol', async (importOriginal) => ({
  ...(await importOriginal<
    typeof import('../src/features/auth/cognitoProtocol')
  >()),
  CognitoProtocol: class {
    constructor(...args: unknown[]) {
      mocks.construct(...args);
    }
    beginSignin = mocks.begin;
    completeSignin = mocks.complete;
    cancel = mocks.cancel;
  },
}));
vi.mock('../src/features/auth/currentUserApi', async (importOriginal) => ({
  ...(await importOriginal<
    typeof import('../src/features/auth/currentUserApi')
  >()),
  getCurrentUser: mocks.me,
}));

const issuer = 'https://cognito-idp.us-west-1.amazonaws.com/us-west-1_TestPool';
const domain = 'https://test.auth.us-west-1.amazoncognito.com';
const callbackA = 'http://127.0.0.1:5173/auth/callback?code=a&state=a';
const callbackB = 'http://127.0.0.1:5173/auth/callback?code=b&state=b';
const account = {
  user: { id: 1, name: 'Samir', role: 'manager' },
  restaurant: {
    id: 7,
    name: 'Test restaurant',
    currency: 'USD',
    timezone: 'UTC',
  },
};
type Credentials = { accessToken: string; expiresAt: number };
let session: typeof import('../src/features/auth/session');
const storage = new Map<string, string>();
const assign = vi.fn(),
  replace = vi.fn();
const removeItem = vi.fn((key: string) => {
  storage.delete(key);
});
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
}
const credentials = (): Credentials => ({
  accessToken: 'access.token',
  expiresAt: Date.now() + 60_000,
});
async function flush() {
  await vi.advanceTimersByTimeAsync(0);
}

beforeEach(async () => {
  vi.resetModules();
  vi.resetAllMocks();
  vi.useFakeTimers();
  storage.clear();
  removeItem.mockImplementation((key) => {
    storage.delete(key);
  });
  vi.stubGlobal('sessionStorage', {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem,
  });
  vi.stubGlobal('window', {
    history: window.history,
    location: {
      origin: 'http://127.0.0.1:5173',
      href: callbackA,
      assign,
      replace,
    },
  });
  vi.stubEnv('VITE_COGNITO_AUTHORITY', issuer);
  vi.stubEnv('VITE_COGNITO_DOMAIN', domain);
  vi.stubEnv('VITE_COGNITO_CLIENT_ID', 'publicclient');
  mocks.begin.mockResolvedValue(domain + '/oauth2/authorize');
  mocks.complete.mockImplementation(async () => credentials());
  mocks.me.mockResolvedValue(account);
  session = await import('../src/features/auth/session');
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe('account session with a persistent protocol owner', () => {
  it('lazily constructs one protocol owner and uses its authorization URL', async () => {
    expect(mocks.construct).not.toHaveBeenCalled();
    await session.startSignIn();
    await session.completeSignIn();
    await session.startSignIn();
    expect(mocks.construct).toHaveBeenCalledTimes(1);
    expect(mocks.construct).toHaveBeenCalledWith(
      {
        issuer,
        domain,
        clientId: 'publicclient',
        redirectUri: 'http://127.0.0.1:5173/auth/callback',
      },
      sessionStorage,
    );
    expect(assign).toHaveBeenCalledWith(domain + '/oauth2/authorize');
  });
  it('uses /me as the account authority and keeps credentials in memory', async () => {
    await session.completeSignIn();
    expect(mocks.complete).toHaveBeenCalledWith(callbackA);
    expect(mocks.me).toHaveBeenCalledWith(
      'access.token',
      expect.any(AbortSignal),
    );
    expect(session.getSession().account).toEqual(account);
    expect(session.accountAccessToken()).toBe('access.token');
    expect(storage.size).toBe(0);
  });
  it('coalesces only the identical active callback URL', async () => {
    const pending = deferred<Credentials>();
    mocks.complete.mockReturnValue(pending.promise);
    const first = session.completeSignIn(callbackA);
    const duplicate = session.completeSignIn(callbackA);
    const unrelated = session.completeSignIn(callbackB);
    await expect(unrelated).rejects.toThrow();
    session.cancelSignInCallback(unrelated);
    expect(mocks.complete).toHaveBeenCalledTimes(1);
    expect(mocks.cancel).not.toHaveBeenCalled();
    pending.resolve(credentials());
    await expect(first).resolves.toEqual(account);
    await expect(duplicate).resolves.toEqual(account);
    expect(mocks.me).toHaveBeenCalledTimes(1);
  });
  it('sanitizes provider errors without authorizing an account', async () => {
    mocks.complete.mockRejectedValue(new Error('private provider detail'));
    await expect(session.completeSignIn()).rejects.not.toThrow(
      'private provider detail',
    );
    expect(mocks.me).not.toHaveBeenCalled();
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
  });
  it('does not authorize denied membership', async () => {
    mocks.me.mockRejectedValue(new Error('private membership detail'));
    await expect(session.completeSignIn()).rejects.not.toThrow(
      'private membership detail',
    );
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
  });
  it.each([NaN, Infinity, -Infinity, 0])(
    'rejects malformed or expired expiry %s before /me',
    async (expiresAt) => {
      mocks.complete.mockResolvedValue({
        accessToken: 'access.token',
        expiresAt,
      });
      await expect(session.completeSignIn()).rejects.toThrow();
      expect(mocks.me).not.toHaveBeenCalled();
      expect(() => session.accountAccessToken()).toThrow();
    },
  );
  it('rechecks expiry after /me', async () => {
    const lookup = deferred<typeof account>();
    mocks.complete.mockResolvedValue({
      accessToken: 'access.token',
      expiresAt: Date.now() + 1000,
    });
    mocks.me.mockReturnValue(lookup.promise);
    const pending = session.completeSignIn();
    const rejected = expect(pending).rejects.toThrow();
    await flush();
    await vi.advanceTimersByTimeAsync(1001);
    lookup.resolve(account);
    await rejected;
    expect(session.getSession().account).toBeNull();
  });
  it('aborts /me and publishes a cleared session even if protocol cancellation and storage fail', async () => {
    const lookup = deferred<typeof account>();
    mocks.me.mockReturnValue(lookup.promise);
    const pending = session.completeSignIn();
    const rejected = expect(pending).rejects.toThrow();
    await flush();
    const signal = mocks.me.mock.calls[0][1] as AbortSignal;
    const listener = vi.fn();
    const unsubscribe = session.subscribeSession(listener);
    mocks.cancel.mockImplementation(() => {
      throw new Error('blocked storage');
    });
    removeItem.mockImplementation(() => {
      throw new Error('blocked storage');
    });
    expect(() => session.clearSession()).not.toThrow();
    expect(signal.aborted).toBe(true);
    expect(listener).toHaveBeenCalled();
    lookup.resolve(account);
    await rejected;
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
    unsubscribe();
  });
  it('does not enter protocol exchange after immediate explicit cancellation', async () => {
    const pending = session.completeSignIn(callbackA);
    const rejected = expect(pending).rejects.toThrow();
    session.clearSession();
    await rejected;
    expect(mocks.complete).not.toHaveBeenCalled();
    expect(mocks.me).not.toHaveBeenCalled();
  });
  it('invalidates a late authorization navigation', async () => {
    const begin = deferred<string>();
    mocks.begin.mockReturnValue(begin.promise);
    const pending = session.startSignIn();
    const rejected = expect(pending).rejects.toThrow();
    session.clearSession();
    begin.resolve(domain + '/oauth2/authorize');
    await rejected;
    expect(assign).not.toHaveBeenCalled();
  });
  it('keeps a newer attempt when an old protocol callback fails', async () => {
    const old = deferred<Credentials>();
    mocks.complete.mockReturnValueOnce(old.promise);
    const pending = session.completeSignIn(callbackA);
    const rejected = expect(pending).rejects.toThrow();
    await flush();
    await session.startSignIn();
    const cancellations = mocks.cancel.mock.calls.length;
    old.reject(new Error('old provider failure'));
    await rejected;
    expect(mocks.cancel).toHaveBeenCalledTimes(cancellations);
    await session.completeSignIn(callbackB);
    expect(session.getSession().account).toEqual(account);
  });
  it('does not let an old finally erase a newer pending callback or its abort controller', async () => {
    const oldLookup = deferred<typeof account>();
    const newLookup = deferred<typeof account>();
    mocks.me
      .mockReturnValueOnce(oldLookup.promise)
      .mockReturnValueOnce(newLookup.promise);
    const old = session.completeSignIn(callbackA);
    const oldRejected = expect(old).rejects.toThrow();
    await flush();
    const oldSignal = mocks.me.mock.calls[0][1] as AbortSignal;
    await session.startSignIn();
    expect(oldSignal.aborted).toBe(true);
    const current = session.completeSignIn(callbackB);
    const currentRejected = expect(current).rejects.toThrow();
    await flush();
    const currentSignal = mocks.me.mock.calls[1][1] as AbortSignal;
    session.cancelSignInCallback(old);
    expect(currentSignal.aborted).toBe(false);
    oldLookup.resolve(account);
    await oldRejected;
    const duplicate = session.completeSignIn(callbackB);
    const duplicateRejected = expect(duplicate).rejects.toThrow();
    expect(mocks.complete).toHaveBeenCalledTimes(2);
    session.cancelSignInCallback(current);
    expect(currentSignal.aborted).toBe(true);
    newLookup.resolve(account);
    await Promise.all([currentRejected, duplicateRejected]);
    expect(session.getSession().account).toBeNull();
  });
  it('expires credentials and clears the account', async () => {
    await session.completeSignIn();
    await vi.advanceTimersByTimeAsync(60_001);
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
    expect(replace).toHaveBeenCalledWith('/login');
  });
  it('does not let an older session timer clear newer credentials', async () => {
    mocks.complete.mockResolvedValueOnce({
      accessToken: 'old.token',
      expiresAt: Date.now() + 1000,
    });
    await session.completeSignIn(callbackA);
    await session.startSignIn();
    await session.completeSignIn(callbackB);
    await vi.advanceTimersByTimeAsync(1001);
    expect(session.accountAccessToken()).toBe('access.token');
    expect(session.getSession().account).toEqual(account);
    expect(replace).not.toHaveBeenCalled();
  });
  it('clears before logout navigation even if cancellation storage fails', async () => {
    await session.completeSignIn();
    mocks.cancel.mockImplementation(() => {
      throw new Error('blocked');
    });
    expect(() => session.signOut()).not.toThrow();
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
    expect(replace).toHaveBeenCalledWith(
      expect.stringContaining('/logout?client_id=publicclient&logout_uri='),
    );
  });
  it('does not restore credentials on reload and can complete a persisted callback without begin', async () => {
    await session.completeSignIn();
    vi.resetModules();
    session = await import('../src/features/auth/session');
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
    await session.completeSignIn(callbackB);
    expect(mocks.begin).not.toHaveBeenCalled();
    expect(session.getSession().account).toEqual(account);
  });
  it('removes only the obsolete transaction key without migrating it', async () => {
    storage.set('restropilot.oidc.transaction', 'old verifier');
    storage.set('unrelated', 'keep');
    await session.startSignIn();
    expect(storage.has('restropilot.oidc.transaction')).toBe(false);
    expect(storage.get('unrelated')).toBe('keep');
  });
  it.each([
    [
      'VITE_COGNITO_AUTHORITY',
      'https://cognito-idp.us-west-1.amazonaws.com/test',
    ],
    ['VITE_COGNITO_DOMAIN', domain + '/'],
    ['VITE_COGNITO_DOMAIN', 'https://test.auth.us-east-1.amazoncognito.com'],
    ['VITE_COGNITO_DOMAIN', 'https://example.com'],
    ['VITE_COGNITO_CLIENT_ID', 'bad client'],
    ['VITE_COGNITO_CLIENT_ID', ''],
  ])(
    'rejects invalid %s configuration through the real pure validator',
    (name, value) => {
      vi.stubEnv(name, value);
      expect(session.authSettings()).toBeNull();
      expect(mocks.construct).not.toHaveBeenCalled();
    },
  );
  it('rejects unapproved origins', () => {
    Object.defineProperty(window.location, 'origin', {
      value: 'http://localhost:5173',
      configurable: true,
    });
    expect(session.authSettings()).toBeNull();
  });
  it('fails closed if validated configuration changes during the page lifetime', async () => {
    await session.startSignIn();
    vi.stubEnv('VITE_COGNITO_CLIENT_ID', 'differentclient');
    await expect(session.completeSignIn()).rejects.toThrow();
    expect(mocks.construct).toHaveBeenCalledTimes(1);
    expect(mocks.complete).not.toHaveBeenCalled();
  });
});

describe('isolated applicant session', () => {
  async function applicant() {
    vi.stubEnv('VITE_RESTAURANT_ONBOARDING_ENABLED', 'true');
    const { AccountError } =
      await import('../src/features/auth/currentUserApi');
    mocks.me.mockRejectedValue(
      new AccountError('denied', 'Access not active.'),
    );
    await expect(session.completeSignIn()).resolves.toBeNull();
  }
  it('retains a denied but signed-in applicant only in memory and never provides an operational token', async () => {
    await applicant();
    expect(session.getSession().applicant).toBe(true);
    expect(session.getSession().account).toBeNull();
    expect(session.applicantAccessToken()).toBe('access.token');
    expect(() => session.accountAccessToken()).toThrow();
    expect(storage.size).toBe(0);
  });
  it('retains the old denied behavior while onboarding is disabled', async () => {
    vi.stubEnv('VITE_RESTAURANT_ONBOARDING_ENABLED', 'false');
    const { AccountError } =
      await import('../src/features/auth/currentUserApi');
    mocks.me.mockRejectedValue(
      new AccountError('denied', 'Access not active.'),
    );
    await expect(session.completeSignIn()).rejects.toThrow();
    expect(() => session.applicantAccessToken()).toThrow();
  });
  it.each([
    'signed-out',
    'unavailable',
    'invalid',
    'timeout',
    'cancelled',
  ] as const)('does not reinterpret %s as an applicant', async (kind) => {
    vi.stubEnv('VITE_RESTAURANT_ONBOARDING_ENABLED', 'true');
    const { AccountError } =
      await import('../src/features/auth/currentUserApi');
    mocks.me.mockRejectedValue(new AccountError(kind, 'Sanitized failure.'));
    await expect(session.completeSignIn()).rejects.toThrow();
    expect(() => session.applicantAccessToken()).toThrow();
  });
  it('requires successful fresh membership before opening operational access', async () => {
    await applicant();
    await expect(session.refreshRestaurantAccess()).resolves.toBe(false);
    expect(() => session.accountAccessToken()).toThrow();
    mocks.me.mockResolvedValue(account);
    await expect(session.refreshRestaurantAccess()).resolves.toBe(true);
    expect(session.getSession().account).toEqual(account);
    expect(session.getSession().applicant).not.toBe(true);
    expect(session.accountAccessToken()).toBe('access.token');
    expect(() => session.applicantAccessToken()).toThrow();
  });
  it('ignores late membership success after sign-out and coalesces an active refresh', async () => {
    await applicant();
    const lookup = deferred<typeof account>();
    mocks.me.mockReturnValue(lookup.promise);
    const first = session.refreshRestaurantAccess();
    expect(session.refreshRestaurantAccess()).toBe(first);
    const rejected = expect(first).rejects.toThrow();
    session.clearSession();
    lookup.resolve(account);
    await rejected;
    expect(session.getSession().account).toBeNull();
    expect(() => session.accountAccessToken()).toThrow();
  });
  it('expires and clears applicant credentials', async () => {
    await applicant();
    await vi.advanceTimersByTimeAsync(60001);
    expect(session.getSession().applicant).not.toBe(true);
    expect(() => session.applicantAccessToken()).toThrow();
    expect(replace).toHaveBeenCalledWith('/login');
  });
  it('keeps PKCE state parameters while using the configured signup page', async () => {
    vi.stubEnv('VITE_RESTAURANT_ONBOARDING_ENABLED', 'true');
    vi.stubEnv('VITE_COGNITO_SELF_REGISTRATION_ENABLED', 'true');
    mocks.begin.mockResolvedValue(
      domain +
        '/oauth2/authorize?state=synthetic&code_challenge=challenge&code_challenge_method=S256&nonce=nonce',
    );
    await session.startSignUp();
    expect(assign).toHaveBeenCalledWith(
      domain +
        '/signup?state=synthetic&code_challenge=challenge&code_challenge_method=S256&nonce=nonce',
    );
  });
  it('does not open signup when self-registration is disabled', async () => {
    await expect(session.startSignUp()).rejects.toThrow('invitation-only');
    expect(assign).not.toHaveBeenCalled();
  });
});
