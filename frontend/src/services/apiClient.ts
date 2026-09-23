import { z } from 'zod';
export const isDemo = import.meta.env.VITE_DATA_MODE !== 'api';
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
export async function request<T>(
  path: string,
  schema: z.ZodType<T>,
  options: RequestInit = {},
): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  const onAbort = () => controller.abort();
  options.signal?.addEventListener('abort', onAbort, { once: true });
  if (options.signal?.aborted) controller.abort();
  try {
    const response = await fetch(`${baseUrl}${path}`, {
      ...options,
      credentials: 'omit',
      headers: { 'Content-Type': 'application/json', ...options.headers },
      signal: controller.signal,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new ApiError(
        response.status === 404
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
    if (error instanceof ApiError) throw error;
    if (controller.signal.aborted)
      throw new ApiError(
        'The request was cancelled or timed out. Please try again.',
      );
    throw new ApiError(
      'Unable to connect to the restaurant service. Check your connection and try again.',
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
