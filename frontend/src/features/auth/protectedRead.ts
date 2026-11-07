import { type ZodType } from 'zod';
import {
  accountAccessToken,
  getSession,
  subscribeSession,
  clearSession,
} from './session';
import { AccountError } from './currentUserApi';
export async function readOwnLowStock<T>(
  restaurantId: number,
  schema: ZodType<T>,
  signal?: AbortSignal,
): Promise<T> {
  const session = getSession();
  const account = session.account;
  if (!account)
    throw new AccountError(
      'signed-out',
      'Please sign in to read configured low stock.',
    );
  if (account.restaurant.id !== restaurantId || account.user.role === 'staff')
    throw new AccountError(
      'denied',
      'This report requires owner or manager access to your own restaurant.',
    );
  const token = accountAccessToken();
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
  )
    throw new AccountError(
      'unavailable',
      'The account service requires a secure connection.',
    );
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, { once: true });
  if (signal?.aborted) abort();
  const unsubscribe = subscribeSession(() => {
    if (getSession().revision !== session.revision) abort();
  });
  const timer = setTimeout(abort, 15000);
  try {
    const response = await fetch(
      `${base}/restaurants/${restaurantId}/inventory/low-stock`,
      {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal,
        credentials: 'omit',
        redirect: 'error',
        cache: 'no-store',
      },
    );
    const ensureCurrent = () => {
      if (
        controller.signal.aborted ||
        getSession().revision !== session.revision
      )
        throw new AccountError('cancelled', 'Report request cancelled.');
    };
    ensureCurrent();
    if (response.status === 401) {
      clearSession();
      throw new AccountError(
        'signed-out',
        'Your sign-in expired. Please sign in again.',
      );
    }
    if (response.status === 403)
      throw new AccountError(
        'denied',
        'You do not have access to this restaurant report.',
      );
    if (!response.ok)
      throw new AccountError(
        'unavailable',
        `The report is unavailable (${response.status}). Please try again.`,
      );
    const body: unknown = await response.json();
    ensureCurrent();
    const result = schema.safeParse(body);
    if (!result.success)
      throw new AccountError(
        'invalid',
        'The report does not match the agreed data format.',
      );
    ensureCurrent();
    accountAccessToken();
    return result.data;
  } catch (error) {
    if (error instanceof AccountError) throw error;
    throw new AccountError(
      controller.signal.aborted ? 'timeout' : 'unavailable',
      controller.signal.aborted
        ? 'Report request cancelled or timed out.'
        : 'Unable to load the report. Please try again.',
    );
  } finally {
    clearTimeout(timer);
    unsubscribe();
    signal?.removeEventListener('abort', abort);
  }
}
