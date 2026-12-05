import { beforeEach, afterEach, expect, it, vi } from 'vitest';
import {
  getVerification,
  submitVerification,
  verificationStatusSchema,
  type VerificationInput,
} from '../src/features/auth/restaurantVerificationApi';
const id = '00000000-0000-4000-8000-000000000001';
const body: VerificationInput = {
  command_ref: id,
  restaurant_name: 'Test Cafe',
  restaurant_address: '1 Example Street',
  contact_name: 'Applicant',
  contact_email: 'applicant@example.test',
  relationship: 'Authorized manager',
};
const pending = {
  request_id: id,
  restaurant_name: 'Test Cafe',
  restaurant_address: '1 Example Street',
  state: 'pending_review',
  version: 1,
  submitted_at: '2026-12-03T12:00:00Z',
  reviewed_at: null,
};
let fetcher: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetcher = vi.fn();
  vi.stubGlobal('fetch', fetcher);
  vi.stubEnv('VITE_API_BASE_URL', 'http://127.0.0.1:8000/api/v1');
});
afterEach(() => {
  vi.useRealTimers();
});
it('reads only own status and uses 404 for an empty application', async () => {
  fetcher
    .mockResolvedValueOnce(new Response('{}', { status: 404 }))
    .mockResolvedValueOnce(Response.json(pending));
  expect(await getVerification('test.token')).toBeNull();
  expect(await getVerification('test.token')).toEqual(pending);
  expect(fetcher).toHaveBeenLastCalledWith(
    'http://127.0.0.1:8000/api/v1/onboarding/restaurant-verification',
    expect.objectContaining({
      method: 'GET',
      credentials: 'omit',
      redirect: 'error',
      cache: 'no-store',
      headers: { Authorization: 'Bearer test.token' },
    }),
  );
});
it.each(['verified_pending_provisioning', 'rejected'])(
  'validates terminal state %s without granting access',
  (state) => {
    expect(
      verificationStatusSchema.safeParse({
        ...pending,
        state,
        version: 2,
        reviewed_at: '2026-12-03T13:00:00Z',
      }).success,
    ).toBe(true);
    expect(
      verificationStatusSchema.safeParse({ ...pending, state }).success,
    ).toBe(false);
  },
);
it('submits the exact command and payload with hardened transport', async () => {
  const receipt = {
    request_id: id,
    command_ref: id,
    submitted_at: pending.submitted_at,
    status_at_submission: 'pending_review',
  };
  fetcher.mockResolvedValue(Response.json(receipt, { status: 201 }));
  expect(await submitVerification('test.token', body)).toEqual(receipt);
  expect(fetcher).toHaveBeenCalledWith(
    expect.any(String),
    expect.objectContaining({
      method: 'POST',
      body: JSON.stringify(body),
      headers: {
        Authorization: 'Bearer test.token',
        'Content-Type': 'application/json',
      },
      credentials: 'omit',
      redirect: 'error',
      cache: 'no-store',
    }),
  );
});
it.each([401, 403, 409, 413, 422, 500, 503])(
  'sanitizes server error %s',
  async (status) => {
    fetcher.mockResolvedValue(
      Response.json({ detail: 'private-token-and-contact' }, { status }),
    );
    await expect(submitVerification('test.token', body)).rejects.not.toThrow(
      'private-token-and-contact',
    );
  },
);
it('rejects a mismatched receipt and extra status fields', async () => {
  fetcher
    .mockResolvedValueOnce(
      Response.json(
        {
          request_id: id,
          command_ref: '00000000-0000-4000-8000-000000000002',
          submitted_at: pending.submitted_at,
          status_at_submission: 'pending_review',
        },
        { status: 201 },
      ),
    )
    .mockResolvedValueOnce(Response.json({ ...pending, role: 'owner' }));
  await expect(submitVerification('test.token', body)).rejects.toThrow(
    'confirm',
  );
  await expect(getVerification('test.token')).rejects.toThrow('confirm');
});
it.each(['bad token', '', 'x'.repeat(16385)])(
  'rejects invalid credentials before networking',
  async (token) => {
    await expect(getVerification(token)).rejects.toThrow();
    expect(fetcher).not.toHaveBeenCalled();
  },
);
it.each([
  'http://untrusted.example/api',
  'https://user:secret@example.test/api',
  'https://example.test/api?token=private',
])('refuses unsafe service address %s', async (base) => {
  vi.stubEnv('VITE_API_BASE_URL', base);
  await expect(getVerification('test.token')).rejects.toThrow();
  expect(fetcher).not.toHaveBeenCalled();
});
it('does not send authority fields or incomplete input', async () => {
  await expect(
    submitVerification('test.token', {
      ...body,
      role: 'owner',
    } as VerificationInput),
  ).rejects.toThrow();
  expect(fetcher).not.toHaveBeenCalled();
});
it('aborts cancelled requests without returning a late status', async () => {
  const controller = new AbortController();
  fetcher.mockImplementation(async () => {
    controller.abort();
    return Response.json(pending);
  });
  await expect(
    getVerification('test.token', controller.signal),
  ).rejects.toMatchObject({ kind: 'cancelled' });
});
