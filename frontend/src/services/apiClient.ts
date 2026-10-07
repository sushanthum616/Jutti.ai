import { z } from 'zod';
export const isDemo = import.meta.env.VITE_DATA_MODE !== 'api';
// Enable the agent independently while unfinished analytics remain in demo mode.
export const isAgentDemo =
  (import.meta.env.VITE_AGENT_MODE || import.meta.env.VITE_DATA_MODE) !== 'api';
const baseUrl = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'
).replace(/\/$/, '');
export class ApiError extends Error {
  constructor(
    message: string,
    public status?: number,
    public detail?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}
const agentBaseUrl = (
  import.meta.env.VITE_AGENT_BASE_URL || 'http://localhost:8001/api/v1'
).replace(/\/$/, '');
export const AGENT_TIMEOUT_MS = 90_000;

export function request<T>(
  path: string,
  schema: z.ZodType<T>,
  options: RequestInit = {},
) {
  return requestService(baseUrl, 15_000, 'restaurant', path, schema, options);
}
export function requestAgent<T>(
  path: string,
  schema: z.ZodType<T>,
  options: RequestInit = {},
) {
  return requestService(
    agentBaseUrl,
    AGENT_TIMEOUT_MS,
    'agent',
    path,
    schema,
    options,
  );
}
async function requestService<T>(
  serviceBaseUrl: string,
  timeoutMs: number,
  service: 'restaurant' | 'agent',
  path: string,
  schema: z.ZodType<T>,
  options: RequestInit = {},
): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  const onAbort = () => controller.abort();
  options.signal?.addEventListener('abort', onAbort, { once: true });
  if (options.signal?.aborted) controller.abort();
  try {
    const response = await fetch(`${serviceBaseUrl}${path}`, {
      ...options,
      credentials: 'omit',
      headers: { 'Content-Type': 'application/json', ...options.headers },
      signal: controller.signal,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new ApiError(
        service === 'agent' && response.status === 503
          ? 'The assistant is unavailable right now (503). Please try again.'
          : service === 'agent' && response.status === 429
            ? 'The assistant is busy (429). Please try again in a moment.'
            : response.status === 404
              ? 'The requested resource or endpoint was not found (404).'
              : response.status === 401
                ? 'Please sign in through your team’s authentication service.'
                : `The service returned an error (${response.status}). Please try again.`,
        response.status,
        body?.detail,
      );
    }
    const body = await response.json().catch(() => {
      throw new ApiError(
        'The server response is not valid JSON. Please contact your backend teammate.',
      );
    });
    const parsed = schema.safeParse(body);
    if (!parsed.success)
      throw new ApiError(
        'The server response does not match the agreed data format. Please contact your backend teammate.',
      );
    return parsed.data;
  } catch (error) {
    if (controller.signal.aborted)
      throw new ApiError(
        service === 'agent'
          ? options.signal?.aborted
            ? 'The assistant request was cancelled.'
            : 'The assistant did not respond within 90 seconds. Please try again.'
          : 'The request was cancelled or timed out. Please try again.',
      );
    if (error instanceof ApiError) throw error;
    throw new ApiError(
      service === 'agent'
        ? 'Unable to connect to the assistant service. Check that the agent is running and try again.'
        : 'Unable to connect to the restaurant service. Check your connection and try again.',
    );
  } finally {
    clearTimeout(timeout);
    options.signal?.removeEventListener('abort', onAbort);
  }
}
export async function demo<T>(
  schema: z.ZodType<T>,
  value: unknown,
  signal?: AbortSignal,
): Promise<T> {
  await new Promise<void>((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const done = () => {
      signal?.removeEventListener('abort', abort);
      resolve();
    };
    const timer = setTimeout(done, 250);
    const abort = () => {
      clearTimeout(timer);
      reject(new DOMException('Aborted', 'AbortError'));
    };
    signal?.addEventListener('abort', abort, { once: true });
  });
  return schema.parse(value);
}
