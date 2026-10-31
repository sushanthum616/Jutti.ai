import { beforeEach, describe, expect, it, vi } from 'vitest';
import { evidenceSchema } from '../src/types/contracts';

const answer = {
  run_id: 'sales-run',
  answer: 'Completed sales were $27.00.',
  generated_at: '2026-01-16T12:00:00Z',
  recommendation: null,
  evidence: [
    {
      tool: 'get_sales_for_dates',
      label: 'Sales revenue · Jan 15, 2026',
      value: '$27.00',
      href: '/dashboard/live',
    },
  ],
};
beforeEach(() => {
  vi.resetModules();
  vi.stubEnv('VITE_DATA_MODE', 'demo');
  vi.stubEnv('VITE_AGENT_MODE', 'api');
  vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8000/api/v1');
  vi.stubEnv('VITE_AGENT_BASE_URL', '');
});

describe('Separate agent boundary', () => {
  it('routes questions to 8001 and normal reads to 8000 without sending restaurant scope or cookies', async () => {
    const fetchMock = vi
      .fn()
      .mockImplementation((url: string) =>
        Promise.resolve(
          Response.json(url.includes('/agent/query') ? answer : []),
        ),
      );
    vi.stubGlobal('fetch', fetchMock);
    const { askAssistant } = await import('../src/features/assistant/api');
    const { getRestaurants } = await import('../src/features/connection/api');
    expect(await askAssistant('Sales on January 15?')).toEqual(answer);
    await getRestaurants();
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      'http://localhost:8001/api/v1/agent/query',
      'http://localhost:8000/api/v1/restaurants',
    ]);
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      question: 'Sales on January 15?',
    });
    expect(fetchMock.mock.calls[0][1].credentials).toBe('omit');
    const { isDemo, isAgentDemo } = await import('../src/services/apiClient');
    expect(isDemo).toBe(true);
    expect(isAgentDemo).toBe(false);
  });
  it('accepts a whole response with both sales and live stock evidence', async () => {
    const mixed = {
      ...answer,
      evidence: [
        ...answer.evidence,
        {
          tool: 'get_stock_levels',
          label: 'Rice · on hand',
          value: '5,000 grams',
          href: '/inventory/live',
        },
      ],
    };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(mixed)));
    const { askAssistant } = await import('../src/features/assistant/api');
    expect(await askAssistant('Sales and rice stock?')).toEqual(mixed);
  });
  it('uses the separate configured agent base and keeps decision requests on the backend', async () => {
    vi.stubEnv('VITE_AGENT_BASE_URL', 'http://agent.example:8001/api/v1/');
    const fetchMock = vi
      .fn()
      .mockImplementation(() => Promise.resolve(Response.json(answer)));
    vi.stubGlobal('fetch', fetchMock);
    const { askAssistant, decide } =
      await import('../src/features/assistant/api');
    await askAssistant('Sales?');
    expect(fetchMock.mock.calls[0][0]).toBe(
      'http://agent.example:8001/api/v1/agent/query',
    );
    // This legacy endpoint is not implemented by the agent. It must never be routed there.
    await expect(
      decide('r1', { status: 'approved', note: '' }),
    ).rejects.toThrow('data format');
    expect(fetchMock.mock.calls[1][0]).toBe(
      'http://localhost:8000/api/v1/recommendations/r1/decision',
    );
  });
  it('inherits legacy API mode only when no explicit agent mode is given', async () => {
    vi.stubEnv('VITE_DATA_MODE', 'api');
    vi.stubEnv('VITE_AGENT_MODE', '');
    expect((await import('../src/services/apiClient')).isAgentDemo).toBe(false);
    vi.resetModules();
    vi.stubEnv('VITE_AGENT_MODE', 'demo');
    expect((await import('../src/services/apiClient')).isAgentDemo).toBe(true);
  });
  it.each([
    [503, 'unavailable'],
    [429, 'busy'],
    [500, '500'],
  ])(
    'reports HTTP %s without synthetic fallback or private error details',
    async (status, text) => {
      vi.stubGlobal(
        'fetch',
        vi
          .fn()
          .mockResolvedValue(
            Response.json(
              { detail: 'private traceback' },
              { status: Number(status) },
            ),
          ),
      );
      const { askAssistant } = await import('../src/features/assistant/api');
      await expect(askAssistant('Sales?')).rejects.toThrow(String(text));
      await expect(askAssistant('Sales?')).rejects.not.toThrow(
        'private traceback',
      );
    },
  );
  it('distinguishes unreachable agent, malformed JSON, invalid links and tool-level unavailability', async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('fetch failed'))
      .mockResolvedValueOnce(new Response('not JSON'))
      .mockResolvedValueOnce(
        Response.json({
          ...answer,
          evidence: [{ ...answer.evidence[0], href: 'https://evil.example' }],
        }),
      )
      .mockResolvedValueOnce(
        Response.json({
          ...answer,
          answer: 'Sales data is unavailable.',
          evidence: [],
        }),
      );
    vi.stubGlobal('fetch', fetchMock);
    const { askAssistant } = await import('../src/features/assistant/api');
    await expect(askAssistant('Sales?')).rejects.toThrow('assistant service');
    await expect(askAssistant('Sales?')).rejects.toThrow('not valid JSON');
    await expect(askAssistant('Sales?')).rejects.toThrow('data format');
    expect((await askAssistant('Sales?')).evidence).toEqual([]);
  });
  it.each(['deadline', 'caller', 'already aborted'])(
    'handles %s cancellation and clears timers',
    async (cause) => {
      vi.useFakeTimers();
      try {
        let networkSignal: AbortSignal | undefined;
        vi.stubGlobal(
          'fetch',
          vi.fn(
            (_url, options: RequestInit) =>
              new Promise((_resolve, reject) => {
                networkSignal = options.signal as AbortSignal;
                const abort = () =>
                  reject(new DOMException('Aborted', 'AbortError'));
                if (networkSignal.aborted) abort();
                else
                  networkSignal.addEventListener('abort', abort, {
                    once: true,
                  });
              }),
          ),
        );
        const { askAssistant } = await import('../src/features/assistant/api');
        const controller = new AbortController();
        if (cause === 'already aborted') controller.abort();
        const result = expect(
          askAssistant('Sales?', controller.signal),
        ).rejects.toThrow(cause === 'deadline' ? '90 seconds' : 'cancelled');
        if (cause === 'deadline') {
          await vi.advanceTimersByTimeAsync(15_000);
          expect(networkSignal?.aborted).toBe(false);
          await vi.advanceTimersByTimeAsync(75_000);
        } else controller.abort();
        await result;
        expect(networkSignal?.aborted).toBe(true);
        expect(vi.getTimerCount()).toBe(0);
      } finally {
        vi.useRealTimers();
      }
    },
  );
});

describe('Evidence route allowlist', () => {
  it.each([
    '/dashboard/live',
    '/dashboard/live?start_date=2026-01-15',
    '/inventory/live',
    '/inventory/live?ingredient_id=1',
    '/finance',
    '/inventory?status=attention',
  ])('accepts %s', (href) => {
    expect(
      evidenceSchema.safeParse({ ...answer.evidence[0], href }).success,
    ).toBe(true);
  });
  it.each([
    'https://evil.example',
    '//evil.example',
    'javascript:alert(1)',
    '/dashboard/live/other',
    '/dashboard/live/../orders',
    '/dashboard/lively',
    '/dashboard/live#bad',
    '/dashboard\\live',
    '/dashboard%2flive',
    '/inventory/lively',
    '/inventory/live/other',
    '/inventory/live/../orders',
    '/inventory/live#bad',
    '/inventory%2flive',
    '/inventory\\live',
  ])('rejects %s', (href) => {
    expect(
      evidenceSchema.safeParse({ ...answer.evidence[0], href }).success,
    ).toBe(false);
  });
});
