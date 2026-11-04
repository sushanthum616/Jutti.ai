import { z } from 'zod';

const id = z.number().int().positive().max(2147483647);
const name = z
  .string()
  .min(1)
  .max(150)
  .refine((value) => value.trim().length > 0 && !value.includes('\0'));
export const currentUserSchema = z.strictObject({
  user: z.strictObject({
    id,
    name,
    role: z.enum(['owner', 'manager', 'staff']),
  }),
  restaurant: z.strictObject({
    id,
    name,
    currency: z.string().regex(/^[A-Z]{3}$/),
    timezone: z
      .string()
      .min(1)
      .max(64)
      .refine((value) => {
        try {
          new Intl.DateTimeFormat('en-US', { timeZone: value });
          return true;
        } catch {
          return false;
        }
      }),
  }),
});
export type CurrentUser = z.infer<typeof currentUserSchema>;
export type AccountErrorKind =
  'signed-out' | 'denied' | 'unavailable' | 'invalid' | 'timeout' | 'cancelled';
export class AccountError extends Error {
  constructor(
    public kind: AccountErrorKind,
    message: string,
  ) {
    super(message);
    this.name = 'AccountError';
  }
}

/** Only /auth/me receives this credential. It never enables operational API access. */
export async function getCurrentUser(
  accessToken: string,
  signal?: AbortSignal,
): Promise<CurrentUser> {
  if (
    !/^[A-Za-z0-9\-._~+/]+=*$/.test(accessToken) ||
    accessToken.length > 16384
  ) {
    throw new AccountError('signed-out', 'Please sign in again.');
  }
  const base = (
    import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'
  ).replace(/\/$/, '');
  const url = new URL(base);
  if (
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    (url.protocol !== 'https:' &&
      !(
        url.protocol === 'http:' &&
        ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
      ))
  ) {
    throw new AccountError(
      'unavailable',
      'The account service requires a secure connection.',
    );
  }
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, { once: true });
  if (signal?.aborted) controller.abort();
  const timeout = setTimeout(abort, 15000);
  try {
    const response = await fetch(`${base}/auth/me`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${accessToken}` },
      credentials: 'omit',
      cache: 'no-store',
      redirect: 'error',
      signal: controller.signal,
    });
    if (response.status === 401)
      throw new AccountError(
        'signed-out',
        'Your sign-in has expired. Please sign in again.',
      );
    if (response.status === 403)
      throw new AccountError(
        'denied',
        'Your account does not have restaurant access. Contact your restaurant administrator.',
      );
    if (!response.ok)
      throw new AccountError(
        'unavailable',
        'Account access is unavailable. Please try again.',
      );
    const body: unknown = await response.json().catch(() => null);
    const result = currentUserSchema.safeParse(body);
    if (!result.success)
      throw new AccountError(
        'invalid',
        'We could not verify your account details. Please contact your administrator.',
      );
    return result.data;
  } catch (error) {
    if (controller.signal.aborted)
      throw new AccountError(
        signal?.aborted ? 'cancelled' : 'timeout',
        signal?.aborted
          ? 'Account lookup cancelled.'
          : 'Account lookup timed out. Please try again.',
      );
    if (error instanceof AccountError) throw error;
    throw new AccountError(
      'unavailable',
      'Unable to connect to the account service. Please try again.',
    );
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener('abort', abort);
  }
}
