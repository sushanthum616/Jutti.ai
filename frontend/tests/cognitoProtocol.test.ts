import { webcrypto, createHash } from 'node:crypto';
import { TextDecoder, TextEncoder } from 'node:util';
import { exportJWK, generateKeyPair, SignJWT, type JWTPayload } from 'jose';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  CognitoProtocol,
  type CognitoProtocolConfig,
} from '../src/features/auth/cognitoProtocol';

const config: CognitoProtocolConfig = {
  issuer: 'https://cognito-idp.us-west-1.amazonaws.com/us-west-1_TestPool',
  domain: 'https://restropilot-test.auth.us-west-1.amazoncognito.com',
  clientId: 'testclient123',
  redirectUri: 'http://127.0.0.1:5173/auth/callback',
};
const slot = 'restropilot.cognito.pending.v1';
const accessToken = 'offline-access-token';
let keys: Awaited<ReturnType<typeof generateKeyPair>>;
let otherKeys: Awaited<ReturnType<typeof generateKeyPair>>;
let jwks: object;
let clock: number;
let protocol: CognitoProtocol;
let fetchMock: ReturnType<typeof vi.fn<typeof fetch>>;
let tokenResponse: unknown;
let authorization: URL;
let idToken: string;

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}
function callback(url = authorization, code = 'offline-code') {
  return (
    config.redirectUri +
    '?code=' +
    encodeURIComponent(code) +
    '&state=' +
    url.searchParams.get('state')
  );
}
function envelope() {
  return JSON.parse(sessionStorage.getItem(slot)!) as {
    id: string;
    value: string;
    createdAt: number;
  };
}
async function signed(
  overrides: JWTPayload = {},
  omit: string[] = [],
  wrongKey = false,
) {
  const seconds = Math.floor(clock / 1000);
  const claims: JWTPayload = {
    iss: config.issuer,
    aud: config.clientId,
    sub: 'offline-subject',
    exp: seconds + 3600,
    iat: seconds,
    nonce: authorization.searchParams.get('nonce')!,
    token_use: 'id',
    ...overrides,
  };
  for (const claim of omit) delete claims[claim];
  return new SignJWT(claims)
    .setProtectedHeader({ alg: 'RS256', kid: 'offline-key' })
    .sign(wrongKey ? otherKeys.privateKey : keys.privateKey);
}
async function begin() {
  authorization = new URL(await protocol.beginSignin());
  idToken = await signed();
  tokenResponse = {
    access_token: accessToken,
    id_token: idToken,
    token_type: 'Bearer',
    expires_in: 3600,
    refresh_token: 'offline-refresh-token',
  };
}
async function invalid(action: Promise<unknown>) {
  await expect(action).rejects.toMatchObject({
    name: 'CognitoProtocolError',
    kind: 'invalid-response',
    message: 'The sign-in response is invalid.',
  });
}
const tokenCalls = () =>
  fetchMock.mock.calls.filter(
    ([url]) => String(url) === config.domain + '/oauth2/token',
  );

beforeAll(async () => {
  vi.stubGlobal('crypto', webcrypto);
  keys = await generateKeyPair('RS256', { extractable: true });
  otherKeys = await generateKeyPair('RS256', { extractable: true });
  jwks = {
    keys: [
      {
        ...(await exportJWK(keys.publicKey)),
        kid: 'offline-key',
        alg: 'RS256',
        use: 'sig',
      },
    ],
  };
});
beforeEach(() => {
  vi.stubGlobal('crypto', webcrypto);
  vi.stubGlobal('TextEncoder', TextEncoder);
  vi.stubGlobal('TextDecoder', TextDecoder);
  clock = 1_800_000_000_000;
  vi.spyOn(Date, 'now').mockImplementation(() => clock);
  sessionStorage.clear();
  localStorage.clear();
  localStorage.setItem('unrelated-local', 'preserved');
  sessionStorage.setItem('unrelated-session', 'preserved');
  fetchMock = vi.fn<typeof fetch>(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url === config.domain + '/oauth2/token')
      return Response.json(tokenResponse);
    if (url === config.issuer + '/.well-known/jwks.json')
      return Response.json(jwks);
    throw new Error('Unexpected network request: ' + url);
  });
  vi.stubGlobal('fetch', fetchMock);
  protocol = new CognitoProtocol(config, sessionStorage, () => clock);
});

describe('CognitoProtocol offline OIDC and JOSE integration', () => {
  it('generates bounded single-use state, nonce and genuine S256 PKCE with openid only', async () => {
    await begin();
    expect(authorization.origin + authorization.pathname).toBe(
      config.domain + '/oauth2/authorize',
    );
    expect(
      Object.fromEntries(
        [
          'client_id',
          'redirect_uri',
          'response_type',
          'response_mode',
          'scope',
          'code_challenge_method',
        ].map((key) => [key, authorization.searchParams.get(key)]),
      ),
    ).toEqual({
      client_id: config.clientId,
      redirect_uri: config.redirectUri,
      response_type: 'code',
      response_mode: 'query',
      scope: 'openid',
      code_challenge_method: 'S256',
    });
    expect(authorization.searchParams.get('state')).toMatch(
      /^[A-Za-z0-9_-]{1,128}$/,
    );
    expect(authorization.searchParams.get('nonce')).toMatch(
      /^[A-Za-z0-9_-]{16,128}$/,
    );
    const pending = envelope();
    const state = JSON.parse(pending.value) as {
      code_verifier: string;
      nonce: string;
    };
    expect(pending.createdAt).toBe(clock);
    expect(pending.value.length).toBeLessThanOrEqual(16384);
    expect(state.nonce).toBe(authorization.searchParams.get('nonce'));
    expect(authorization.searchParams.get('code_challenge')).toBe(
      createHash('sha256').update(state.code_verifier).digest('base64url'),
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('verifies a genuine signature and returns only access token and millisecond expiry without persisting tokens', async () => {
    await begin();
    const verifier = (JSON.parse(envelope().value) as { code_verifier: string })
      .code_verifier;
    const writes = vi.spyOn(Storage.prototype, 'setItem');
    const code = 'offline+code /&=';
    const result = await protocol.completeSignin(callback(authorization, code));
    expect(result).toEqual({ accessToken, expiresAt: clock + 3_600_000 });
    expect(Object.isFrozen(result)).toBe(true);
    expect(tokenCalls()).toHaveLength(1);
    const init = tokenCalls()[0][1] as RequestInit;
    const body = new URLSearchParams(String(init.body));
    expect([...body].sort()).toEqual([
      ['client_id', config.clientId],
      ['code', code],
      ['code_verifier', verifier],
      ['grant_type', 'authorization_code'],
      ['redirect_uri', config.redirectUri],
    ]);
    expect(init).toMatchObject({
      method: 'POST',
      credentials: 'omit',
      redirect: 'error',
      cache: 'no-store',
    });
    expect(
      new Request(config.domain + '/oauth2/token', init).headers.get(
        'content-type',
      ),
    ).toMatch(/^application\/x-www-form-urlencoded(?:;|$)/i);
    expect(init.signal).toBeInstanceOf(AbortSignal);
    expect(init.signal?.aborted).toBe(false);
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
      config.domain + '/oauth2/token',
      config.issuer + '/.well-known/jwks.json',
    ]);
    expect(writes).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(slot)).toBeNull();
    expect({ ...sessionStorage }).toEqual({ 'unrelated-session': 'preserved' });
    expect({ ...localStorage }).toEqual({ 'unrelated-local': 'preserved' });
  });

  it.each([
    ['wrong signature', {}, [], true],
    ['wrong issuer', { iss: 'https://attacker.example' }],
    ['wrong audience', { aud: 'another-client' }],
    ['wrong nonce', { nonce: 'another-nonce' }],
    ['expired', { exp: 1_799_999_999 }],
    ['future issued-at', { iat: 1_800_000_001 }],
    ['expiry before issued-at', { iat: 1_799_999_999, exp: 1_799_999_998 }],
    ['wrong authorized party', { azp: 'another-client' }],
    [
      'multiple audiences without authorized party',
      { aud: [config.clientId, 'other'] },
    ],
    ['wrong token use', { token_use: 'access' }],
    ['blank subject', { sub: ' ' }],
    ['oversized subject', { sub: 's'.repeat(257) }],
    ['string issued-at', { iat: '1800000000' }],
    ...['iss', 'aud', 'sub', 'exp', 'iat', 'nonce', 'token_use'].map(
      (claim) => ['missing ' + claim, {}, [claim]],
    ),
  ] as [string, JWTPayload, string[]?, boolean?][])(
    'rejects ID token with %s',
    async (_name, claims, omit, wrongKey) => {
      await begin();
      tokenResponse = {
        ...(tokenResponse as object),
        id_token: await signed(claims, omit, wrongKey),
      };
      await invalid(protocol.completeSignin(callback()));
      expect(sessionStorage.getItem(slot)).toBeNull();
    },
  );

  it('accepts multiple audiences only with the configured authorized party', async () => {
    await begin();
    tokenResponse = {
      ...(tokenResponse as object),
      id_token: await signed({
        aud: [config.clientId, 'other'],
        azp: config.clientId,
      }),
    };
    await expect(protocol.completeSignin(callback())).resolves.toMatchObject({
      accessToken,
    });
  });

  it.each([
    ['malformed ID token', { id_token: 'not.a.jwt' }],
    ['missing ID token', { id_token: undefined }],
    ['missing access token', { access_token: undefined }],
    ['blank access token', { access_token: '' }],
    ['invalid access token characters', { access_token: 'secret token' }],
    ['oversized access token', { access_token: 'a'.repeat(16385) }],
    [
      'missing duration with absolute expiry',
      { expires_in: undefined, expires_at: 1_800_003_600 },
    ],
    ['zero expiry', { expires_in: 0 }],
    ['negative expiry', { expires_in: -1 }],
    ['subsecond expiry', { expires_in: 0.9 }],
    ['boolean expiry', { expires_in: true }],
    ['array expiry', { expires_in: [3600] }],
    ['invalid expiry', { expires_in: 'invalid' }],
    ['unsafe expiry', { expires_in: Number.MAX_SAFE_INTEGER }],
    ['infinite expiry string', { expires_in: 'Infinity' }],
    ['overflow expiry string', { expires_in: '1e309' }],
    ['wrong token type', { token_type: 'Basic' }],
    ['missing token type', { token_type: undefined }],
  ])('rejects token response with %s', async (_name, overrides) => {
    await begin();
    tokenResponse = { ...(tokenResponse as object), ...overrides };
    await invalid(protocol.completeSignin(callback()));
  });

  it.each([3600.75, '3600.75'])(
    'floors the clock and expiry duration %s and ignores absolute expiry',
    async (expiresIn) => {
      clock += 750;
      await begin();
      tokenResponse = {
        ...(tokenResponse as object),
        expires_in: expiresIn,
        expires_at: 1_800_000_001,
      };
      await expect(protocol.completeSignin(callback())).resolves.toEqual({
        accessToken,
        expiresAt: 1_800_003_600_000,
      });
    },
  );

  it.each(['replace', 'cancel'] as const)(
    'invalidates an older pending PKCE operation using %s',
    async (action) => {
      const gate = deferred<void>();
      const digest = webcrypto.subtle.digest.bind(webcrypto.subtle);
      const blocked = vi
        .spyOn(webcrypto.subtle, 'digest')
        .mockImplementationOnce(async (...args) => {
          await gate.promise;
          return digest(...args);
        });
      const older = protocol.beginSignin();
      const rejected = expect(older).rejects.toMatchObject({
        kind: 'cancelled',
      });
      await vi.waitFor(() => expect(blocked).toHaveBeenCalledTimes(1));
      if (action === 'replace') await begin();
      else protocol.cancel();
      const newerState = sessionStorage.getItem(slot);
      gate.resolve();
      await rejected;
      expect(sessionStorage.getItem(slot)).toBe(newerState);
      if (action === 'replace') {
        await expect(
          protocol.completeSignin(callback()),
        ).resolves.toMatchObject({ accessToken });
      } else {
        expect(newerState).toBeNull();
        expect(fetchMock).not.toHaveBeenCalled();
      }
    },
  );
  it('consumes state before exchange, blocks concurrent duplicates and rejects replay after reload', async () => {
    await begin();
    const gate = deferred<Response>();
    fetchMock.mockImplementationOnce(() => gate.promise);
    const first = protocol.completeSignin(callback());
    await vi.waitFor(() => expect(tokenCalls()).toHaveLength(1));
    await invalid(protocol.completeSignin(callback()));
    await invalid(
      new CognitoProtocol(config, sessionStorage, () => clock).completeSignin(
        callback(),
      ),
    );
    gate.resolve(Response.json(tokenResponse));
    await expect(first).resolves.toMatchObject({ accessToken });
    await invalid(protocol.completeSignin(callback()));
    expect(tokenCalls()).toHaveLength(1);
  });

  it('rejects expired state at the five minute deadline without exchanging', async () => {
    await begin();
    clock += 300_000;
    await invalid(protocol.completeSignin(callback()));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('replaces a previous transaction and preserves the new one when the old callback arrives', async () => {
    await begin();
    const old = callback();
    await begin();
    await invalid(protocol.completeSignin(old));
    await expect(protocol.completeSignin(callback())).resolves.toMatchObject({
      accessToken,
    });
    expect(tokenCalls()).toHaveLength(1);
  });

  it.each([
    ['token', 'cancel'],
    ['jwks', 'cancel'],
    ['token', 'replace'],
    ['jwks', 'replace'],
  ] as const)(
    'invalidates a callback awaiting %s using %s and lets a replacement complete',
    async (stage, action) => {
      await begin();
      const gate = deferred<Response>();
      const original = fetchMock.getMockImplementation()!;
      fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
        if (
          String(input).endsWith(
            stage === 'token' ? '/oauth2/token' : '/.well-known/jwks.json',
          )
        )
          return gate.promise;
        return original(input);
      });
      const pending = protocol.completeSignin(callback());
      const rejected = expect(pending).rejects.toMatchObject({
        kind: 'cancelled',
        message: 'Sign-in was cancelled.',
      });
      await vi.waitFor(() =>
        expect(
          fetchMock.mock.calls.some(([url]) =>
            String(url).endsWith(
              stage === 'token' ? '/oauth2/token' : '/.well-known/jwks.json',
            ),
          ),
        ).toBe(true),
      );
      const oldResponse = tokenResponse;
      if (action === 'cancel') {
        protocol.cancel();
        expect(sessionStorage.getItem(slot)).toBeNull();
      }
      await begin();
      const newerState = sessionStorage.getItem(slot);
      gate.resolve(Response.json(stage === 'token' ? oldResponse : jwks));
      await rejected;
      expect(sessionStorage.getItem(slot)).toBe(newerState);
      fetchMock.mockImplementation(original);
      await expect(protocol.completeSignin(callback())).resolves.toMatchObject({
        accessToken,
      });
    },
  );

  it.each([
    ['issuer', 'https://attacker.example/pool'],
    ['issuer', config.issuer + '?redirect=attacker'],
    [
      'issuer',
      config.issuer.replace('us-west-1_TestPool', 'us-east-1_TestPool'),
    ],
    ['domain', 'https://attacker.example'],
    ['domain', config.domain + '.attacker.example'],
    ['domain', config.domain.replace('us-west-1', 'us-east-1')],
    ['domain', config.domain + '/oauth2/token'],
    ['domain', config.domain + '?x=1'],
    ['domain', config.domain.replace('https://', 'https://user:secret@')],
    ['domain', config.domain.replace('https:', 'http:')],
    ['redirectUri', 'https://attacker.example/auth/callback'],
    ['clientId', 'bad client'],
  ])(
    'rejects untrusted %s configuration %s without network requests',
    (key, value) => {
      expect(
        () => new CognitoProtocol({ ...config, [key]: value }, sessionStorage),
      ).toThrow('The sign-in response is invalid.');
      expect(fetchMock).not.toHaveBeenCalled();
    },
  );

  it.each([
    '?code=secret&state=missing',
    '?code=secret&state=bad.state',
    '?code=secret&state=STATE&state=duplicate',
    '?code=secret&code=duplicate&state=STATE',
    '?code=secret&error=private&state=STATE',
    '?error=access_denied&error_description=private&state=STATE',
    '?code=secret&iss=https://attacker.example&state=STATE',
    '?code=secret&state=STATE#private',
  ])('sanitizes invalid/provider-error callbacks %s', async (query) => {
    await begin();
    await invalid(
      protocol.completeSignin(
        config.redirectUri +
          query.replace('STATE', authorization.searchParams.get('state')!),
      ),
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('ignores hostile JWT key URLs and fetches only configured keys', async () => {
    await begin();
    const claims = JSON.parse(
      Buffer.from(idToken.split('.')[1], 'base64url').toString(),
    ) as JWTPayload;
    tokenResponse = {
      ...(tokenResponse as object),
      id_token: await new SignJWT(claims)
        .setProtectedHeader({
          alg: 'RS256',
          kid: 'offline-key',
          jku: 'https://attacker.example/jwks',
          x5u: 'https://attacker.example/cert',
        })
        .sign(otherKeys.privateKey),
    };
    await invalid(protocol.completeSignin(callback()));
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
      config.domain + '/oauth2/token',
      config.issuer + '/.well-known/jwks.json',
    ]);
  });

  it('rejects a genuinely signed HS256 token despite valid claims', async () => {
    await begin();
    const claims = JSON.parse(
      Buffer.from(idToken.split('.')[1], 'base64url').toString(),
    ) as JWTPayload;
    const symmetricKey = new Uint8Array(32).fill(7);
    tokenResponse = {
      ...(tokenResponse as object),
      id_token: await new SignJWT(claims)
        .setProtectedHeader({ alg: 'HS256', kid: 'offline-key' })
        .sign(symmetricKey),
    };
    await invalid(protocol.completeSignin(callback()));
  });

  it.each(['invalid', 'unavailable'] as const)(
    'rejects %s JWKS without returning a session',
    async (mode) => {
      await begin();
      const original = fetchMock.getMockImplementation()!;
      fetchMock.mockImplementation(async (input, init) => {
        if (String(input).endsWith('/.well-known/jwks.json')) {
          return mode === 'invalid'
            ? Response.json({ keys: [{ kty: 'invalid', kid: 'offline-key' }] })
            : new Response('private key service failure', { status: 503 });
        }
        return original(input, init);
      });
      await invalid(protocol.completeSignin(callback()));
    },
  );

  it('rejects access expiry elapsing while awaiting valid ID-token keys', async () => {
    await begin();
    tokenResponse = { ...(tokenResponse as object), expires_in: 1 };
    const gate = deferred<Response>();
    const original = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) =>
      String(input).endsWith('/.well-known/jwks.json')
        ? gate.promise
        : original(input, init),
    );
    const pending = protocol.completeSignin(callback());
    const rejected = invalid(pending);
    await vi.waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([url]) =>
          String(url).endsWith('/.well-known/jwks.json'),
        ),
      ).toBe(true),
    );
    clock += 1000;
    gate.resolve(Response.json(jwks));
    await rejected;
  });

  it.each([
    ['id', 'different-state'],
    ['authority', 'https://attacker.example'],
    ['client_id', 'another-client'],
    ['redirect_uri', 'https://attacker.example/callback'],
    ['scope', 'openid profile'],
    ['response_mode', 'fragment'],
    ['code_verifier', ''],
    ['code_verifier', 'short'],
    ['code_verifier', 'a'.repeat(129)],
    ['code_verifier', '!'.repeat(43)],
    ['code_verifier', 12345],
    ['nonce', ''],
    ['client_secret', 'private-secret'],
    ['extraTokenParams', { redirect_uri: 'https://attacker.example' }],
  ])(
    'rejects saved state with tampered %s before exchange',
    async (key, value) => {
      await begin();
      const pending = envelope();
      const saved = JSON.parse(pending.value) as Record<string, unknown>;
      saved[key as string] = value;
      pending.value = JSON.stringify(saved);
      sessionStorage.setItem(slot, JSON.stringify(pending));
      await invalid(protocol.completeSignin(callback()));
      expect(fetchMock).not.toHaveBeenCalled();
      expect(sessionStorage.getItem(slot)).toBeNull();
    },
  );
  it.each([
    [
      'HTTP error',
      () =>
        new Response('private code=offline-code token=secret', { status: 500 }),
    ],
    [
      'malformed JSON',
      () =>
        new Response('private malformed response', {
          headers: { 'Content-Type': 'application/json' },
        }),
    ],
    [
      'OAuth error alongside otherwise valid tokens',
      () =>
        Response.json({ ...(tokenResponse as object), error: 'invalid_grant' }),
    ],
    ['null JSON', () => Response.json(null)],
    ['array JSON', () => Response.json([])],
    [
      'redirect refused by fetch',
      () => {
        throw new TypeError('private redirect target');
      },
    ],
  ] as const)('sanitizes %s and consumes state', async (_name, response) => {
    await begin();
    fetchMock.mockImplementationOnce(async () => response());
    vi.useFakeTimers();
    try {
      const timerCount = vi.getTimerCount();
      await invalid(protocol.completeSignin(callback()));
      await vi.advanceTimersByTimeAsync(0);
      expect(vi.getTimerCount()).toBe(timerCount);
      expect(sessionStorage.getItem(slot)).toBeNull();
      await invalid(protocol.completeSignin(callback()));
      expect(fetchMock).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it.each(['headers', 'body'] as const)(
    'aborts a token request stalled at %s after 15 seconds and consumes state',
    async (stage) => {
      await begin();
      const started = deferred<void>();
      fetchMock.mockImplementationOnce((_input, init) => {
        const signal = init?.signal;
        if (stage === 'headers') {
          return new Promise<Response>((_resolve, reject) => {
            signal?.addEventListener('abort', () => reject(signal.reason), {
              once: true,
            });
            started.resolve();
          });
        }
        const response = new Response(
          new ReadableStream({
            start(controller) {
              signal?.addEventListener(
                'abort',
                () => controller.error(signal.reason),
                {
                  once: true,
                },
              );
            },
          }),
        );
        const json = response.json.bind(response);
        vi.spyOn(response, 'json').mockImplementation(() => {
          started.resolve();
          return json();
        });
        return Promise.resolve(response);
      });
      vi.useFakeTimers();
      try {
        const timerCount = vi.getTimerCount();
        const rejected = invalid(protocol.completeSignin(callback()));
        await started.promise;
        const signal = tokenCalls()[0][1]?.signal;
        await vi.advanceTimersByTimeAsync(14_999);
        expect(signal?.aborted).toBe(false);
        await vi.advanceTimersByTimeAsync(1);
        expect(signal?.aborted).toBe(true);
        await rejected;
        expect(vi.getTimerCount()).toBe(timerCount);
        expect(sessionStorage.getItem(slot)).toBeNull();
        await invalid(protocol.completeSignin(callback()));
        expect(fetchMock).toHaveBeenCalledTimes(1);
      } finally {
        vi.useRealTimers();
      }
    },
  );
});
