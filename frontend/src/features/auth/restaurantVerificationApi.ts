import { z } from 'zod';
import { AccountError } from './currentUserApi';

export const onboardingEnabled = () =>
  import.meta.env.VITE_RESTAURANT_ONBOARDING_ENABLED === 'true';
const text = (max: number) =>
  z
    .string()
    .min(1)
    .max(max)
    .refine((value) => !!value.trim() && !value.includes('\0'));
const uuid = z.string().uuid();
export const verificationInputSchema = z.strictObject({
  command_ref: uuid,
  restaurant_name: text(150),
  restaurant_address: text(500),
  contact_name: text(150),
  contact_email: text(254).email(),
  relationship: text(300),
});
export type VerificationInput = z.infer<typeof verificationInputSchema>;
const timestamp = z.iso.datetime({ offset: true });
export const verificationStatusSchema = z
  .strictObject({
    request_id: uuid,
    restaurant_name: text(150),
    restaurant_address: text(500),
    state: z.enum([
      'pending_review',
      'verified_pending_provisioning',
      'rejected',
    ]),
    version: z.number().int(),
    submitted_at: timestamp,
    reviewed_at: timestamp.nullable(),
  })
  .refine((value) =>
    value.state === 'pending_review'
      ? value.version === 1 && value.reviewed_at === null
      : value.version === 2 && value.reviewed_at !== null,
  );
export type VerificationStatus = z.infer<typeof verificationStatusSchema>;
const receiptSchema = z.strictObject({
  request_id: uuid,
  command_ref: uuid,
  submitted_at: timestamp,
  status_at_submission: z.literal('pending_review'),
});
export class VerificationError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request(
  token: string,
  input?: VerificationInput,
  signal?: AbortSignal,
) {
  if (!/^[A-Za-z0-9\-._~+/]+=*$/.test(token) || token.length > 16384)
    throw new AccountError('signed-out', 'Please sign in again.');
  const base = (
    import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'
  ).replace(/\/$/, '');
  let url: URL;
  try {
    url = new URL(base);
  } catch {
    throw new VerificationError(0, 'The application service is unavailable.');
  }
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
    throw new VerificationError(
      0,
      'The application service requires a secure connection.',
    );
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (signal?.aborted)
    throw new AccountError('cancelled', 'Application request cancelled.');
  signal?.addEventListener('abort', abort, { once: true });
  const timer = setTimeout(abort, 15000);
  try {
    const response = await fetch(base + '/onboarding/restaurant-verification', {
      method: input ? 'POST' : 'GET',
      headers: {
        Authorization: `Bearer ${token}`,
        ...(input ? { 'Content-Type': 'application/json' } : {}),
      },
      ...(input ? { body: JSON.stringify(input) } : {}),
      credentials: 'omit',
      cache: 'no-store',
      redirect: 'error',
      signal: controller.signal,
    });
    if (controller.signal.aborted) throw new Error('Cancelled');
    if (response.status === 401)
      throw new AccountError(
        'signed-out',
        'Your sign-in expired. Please sign in again.',
      );
    if (!input && response.status === 404) return null;
    if (response.status !== (input ? 201 : 200)) {
      const messages: Record<number, string> = {
        403: 'Application access is unavailable. Contact the team.',
        409: 'An application already exists or this submission conflicts. Check your application status.',
        413: 'The application is too large. Please shorten your details.',
        422: 'Please check your application details.',
      };
      throw new VerificationError(
        response.status,
        messages[response.status] ||
          'We could not confirm the result. Check your status or retry the same application.',
      );
    }
    const body: unknown = await response.json().catch(() => null);
    if (controller.signal.aborted) throw new Error('Cancelled');
    const result = (input ? receiptSchema : verificationStatusSchema).safeParse(
      body,
    );
    if (
      !result.success ||
      (input &&
        'command_ref' in result.data &&
        result.data.command_ref !== input.command_ref)
    )
      throw new VerificationError(
        0,
        'We could not confirm the response. Check your application status.',
      );
    return result.data;
  } catch (error) {
    if (controller.signal.aborted)
      throw new AccountError(
        signal?.aborted ? 'cancelled' : 'timeout',
        signal?.aborted
          ? 'Application request cancelled.'
          : 'The request timed out. Check your status before retrying.',
      );
    if (error instanceof AccountError || error instanceof VerificationError)
      throw error;
    throw new VerificationError(
      0,
      'Unable to confirm the result. Check your status or retry the same application.',
    );
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
  }
}
export async function getVerification(
  token: string,
  signal?: AbortSignal,
): Promise<VerificationStatus | null> {
  const result = await request(token, undefined, signal);
  return result === null ? null : verificationStatusSchema.parse(result);
}
export async function submitVerification(
  token: string,
  value: VerificationInput,
  signal?: AbortSignal,
) {
  const input = verificationInputSchema.parse(value);
  if (new TextEncoder().encode(JSON.stringify(input)).length > 8192)
    throw new VerificationError(
      413,
      'The application is too large. Please shorten your details.',
    );
  return receiptSchema.parse(await request(token, input, signal));
}
