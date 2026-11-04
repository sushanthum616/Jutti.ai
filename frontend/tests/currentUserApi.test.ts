import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  currentUserSchema,
  getCurrentUser,
} from '../src/features/auth/currentUserApi';
const context = {
  user: { id: 42, name: ' Samir ', role: 'manager' },
  restaurant: {
    id: 9,
    name: 'Kitchen',
    currency: 'USD',
    timezone: 'America/Los_Angeles',
  },
};
beforeEach(() =>
  vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000/api/v1'),
);
describe('Backend account context', () => {
  it('reads only /auth/me with a nonpersisted access token and preserves authoritative names', async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json(context));
    vi.stubGlobal('fetch', fetcher);
    expect(await getCurrentUser('synthetic.access.token')).toEqual(context);
    expect(fetcher).toHaveBeenCalledWith(
      'http://localhost:8000/api/v1/auth/me',
      expect.objectContaining({
        method: 'GET',
        credentials: 'omit',
        cache: 'no-store',
        redirect: 'error',
        headers: { Authorization: 'Bearer synthetic.access.token' },
      }),
    );
    expect(fetcher.mock.calls[0][1].body).toBeUndefined();
  });
  it.each([
    [401, 'signed-out'],
    [403, 'denied'],
    [503, 'unavailable'],
    [500, 'unavailable'],
  ])('sanitizes HTTP %s', async (status, kind) => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          Response.json(
            { detail: 'private credential traceback' },
            { status: Number(status) },
          ),
        ),
    );
    await expect(getCurrentUser('synthetic.token')).rejects.toMatchObject({
      kind,
    });
    await expect(getCurrentUser('synthetic.token')).rejects.not.toThrow(
      'private',
    );
  });
  it.each(['', 'bad\r\nheader', 'Bearer token', 'x'.repeat(16385)])(
    'rejects invalid credentials before network',
    async (token) => {
      const fetcher = vi.fn();
      vi.stubGlobal('fetch', fetcher);
      await expect(getCurrentUser(token)).rejects.toMatchObject({
        kind: 'signed-out',
      });
      expect(fetcher).not.toHaveBeenCalled();
    },
  );
  it('rejects insecure remote credential transport', async () => {
    vi.stubEnv('VITE_API_BASE_URL', 'http://backend.example/api/v1');
    const fetcher = vi.fn();
    vi.stubGlobal('fetch', fetcher);
    await expect(getCurrentUser('synthetic.token')).rejects.toMatchObject({
      kind: 'unavailable',
    });
    expect(fetcher).not.toHaveBeenCalled();
  });
  it.each([
    { ...context, user: { ...context.user, role: 'admin' } },
    { ...context, user: { ...context.user, id: 0 } },
    { ...context, user: { ...context.user, name: ' ' } },
    {
      ...context,
      restaurant: { ...context.restaurant, timezone: 'fictional/zone' },
    },
    { ...context, restaurant: { ...context.restaurant, currency: 'usd' } },
    { ...context, token: 'unexpected' },
    { ...context, user: { ...context.user, email: 'unexpected@example.test' } },
  ])('rejects invalid or expanded context without defaults', (body) =>
    expect(currentUserSchema.safeParse(body).success).toBe(false),
  );
  it('sanitizes malformed and network failures', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(new Response('invalid'))
        .mockRejectedValueOnce(new Error('secret')),
    );
    await expect(getCurrentUser('synthetic.token')).rejects.toMatchObject({
      kind: 'invalid',
    });
    await expect(getCurrentUser('synthetic.token')).rejects.toMatchObject({
      kind: 'unavailable',
    });
  });
  it.each(['timeout', 'cancelled'])(
    'handles %s and cleans timers',
    async (kind) => {
      vi.useFakeTimers();
      try {
        vi.stubGlobal(
          'fetch',
          vi.fn(
            (_url, options) =>
              new Promise((_resolve, reject) =>
                options.signal.addEventListener('abort', () =>
                  reject(new DOMException('Aborted', 'AbortError')),
                ),
              ),
          ),
        );
        const caller = new AbortController();
        const result = expect(
          getCurrentUser('synthetic.token', caller.signal),
        ).rejects.toMatchObject({ kind });
        if (kind === 'cancelled') caller.abort();
        else await vi.advanceTimersByTimeAsync(15000);
        await result;
        expect(vi.getTimerCount()).toBe(0);
      } finally {
        vi.useRealTimers();
      }
    },
  );
});
