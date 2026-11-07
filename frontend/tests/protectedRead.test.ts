import { beforeEach, afterEach, it, expect, vi } from 'vitest';
import { z } from 'zod';
const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  token: vi.fn(),
  subscribe: vi.fn(),
  clear: vi.fn(),
}));
vi.mock('../src/features/auth/session', () => ({
  getSession: mocks.get,
  accountAccessToken: mocks.token,
  subscribeSession: mocks.subscribe,
  clearSession: mocks.clear,
}));
import { readOwnLowStock } from '../src/features/auth/protectedRead';
const session = {
  revision: 1,
  account: { user: { role: 'manager' }, restaurant: { id: 7 } },
};
let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  vi.clearAllMocks();
  mocks.get.mockReturnValue(session);
  mocks.token.mockReturnValue('access.token');
  mocks.subscribe.mockReturnValue(() => {});
  fetchMock = vi
    .fn()
    .mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );
  vi.stubGlobal('fetch', fetchMock);
  vi.stubEnv('VITE_API_BASE_URL', 'http://127.0.0.1:8000/api/v1');
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});
it('sends credentials only to the backend own-restaurant route without redirects or storage', async () => {
  await readOwnLowStock(7, z.object({ ok: z.boolean() }));
  expect(fetchMock).toHaveBeenCalledWith(
    'http://127.0.0.1:8000/api/v1/restaurants/7/inventory/low-stock',
    expect.objectContaining({
      credentials: 'omit',
      redirect: 'error',
      cache: 'no-store',
      headers: { Authorization: 'Bearer access.token' },
    }),
  );
});
it.each([
  null,
  { user: { role: 'staff' }, restaurant: { id: 7 } },
  { user: { role: 'manager' }, restaurant: { id: 8 } },
])(
  'rejects missing, staff or foreign membership without a request',
  async (account) => {
    mocks.get.mockReturnValue({ revision: 1, account });
    await expect(readOwnLowStock(7, z.unknown())).rejects.toThrow();
    expect(fetchMock).not.toHaveBeenCalled();
  },
);
it.each([401, 403, 503])(
  'sanitizes %s without demo success',
  async (status) => {
    fetchMock.mockResolvedValue(new Response('private', { status }));
    await expect(readOwnLowStock(7, z.unknown())).rejects.not.toThrow(
      'private',
    );
    if (status === 401) expect(mocks.clear).toHaveBeenCalled();
  },
);
it('rejects a late response from a previous account', async () => {
  fetchMock.mockImplementation(async () => {
    mocks.get.mockReturnValue({ ...session, revision: 2 });
    return new Response(JSON.stringify({ ok: true }));
  });
  await expect(readOwnLowStock(7, z.unknown())).rejects.toThrow('cancelled');
});
it('rejects insecure nonlocal API configuration', async () => {
  vi.stubEnv('VITE_API_BASE_URL', 'http://example.com/api/v1');
  await expect(readOwnLowStock(7, z.unknown())).rejects.toThrow('secure');
  expect(fetchMock).not.toHaveBeenCalled();
});

it('keeps the new account when an old request receives a late 401', async () => {
  let resolve!: (response: Response) => void;
  fetchMock.mockReturnValue(
    new Promise<Response>((done) => {
      resolve = done;
    }),
  );
  const request = readOwnLowStock(7, z.unknown());
  const rejected = expect(request).rejects.toMatchObject({ kind: 'cancelled' });
  // Revision validation must protect the new account even before a subscription runs.
  const replacement = {
    ...session,
    revision: 2,
    account: {
      user: { role: 'owner' },
      restaurant: { id: 8 },
    },
  };
  mocks.get.mockReturnValue(replacement);
  resolve(new Response('private old account response', { status: 401 }));
  await rejected;
  expect(mocks.clear).not.toHaveBeenCalled();
  expect(mocks.get()).toBe(replacement);
});
it.each([200, 401, 403])(
  'ignores an aborted request response with status %s before processing it',
  async (status) => {
    let resolve!: (response: Response) => void;
    fetchMock.mockReturnValue(
      new Promise<Response>((done) => {
        resolve = done;
      }),
    );
    const controller = new AbortController();
    const schema = z.unknown();
    const parse = vi.spyOn(schema, 'safeParse');
    const response = new Response('private response', { status });
    const json = vi.spyOn(response, 'json');
    const request = readOwnLowStock(7, schema, controller.signal);
    const rejected = expect(request).rejects.toMatchObject({
      kind: 'cancelled',
    });
    controller.abort();
    resolve(response);
    await rejected;
    expect(mocks.clear).not.toHaveBeenCalled();
    expect(json).not.toHaveBeenCalled();
    expect(parse).not.toHaveBeenCalled();
  },
);
it('ignores an account change while the response body is pending', async () => {
  let resolve!: (body: unknown) => void;
  const response = new Response('{}');
  vi.spyOn(response, 'json').mockReturnValue(
    new Promise((done) => {
      resolve = done;
    }),
  );
  fetchMock.mockResolvedValue(response);
  const schema = z.unknown();
  const parse = vi.spyOn(schema, 'safeParse');
  const request = readOwnLowStock(7, schema);
  const rejected = expect(request).rejects.toMatchObject({ kind: 'cancelled' });
  await Promise.resolve();
  mocks.get.mockReturnValue({ ...session, revision: 2 });
  resolve({ ok: true });
  await rejected;
  expect(parse).not.toHaveBeenCalled();
  expect(mocks.clear).not.toHaveBeenCalled();
});
it('preserves denial without clearing the current session', async () => {
  fetchMock.mockResolvedValue(new Response('private', { status: 403 }));
  await expect(readOwnLowStock(7, z.unknown())).rejects.toMatchObject({
    kind: 'denied',
  });
  expect(mocks.clear).not.toHaveBeenCalled();
});
