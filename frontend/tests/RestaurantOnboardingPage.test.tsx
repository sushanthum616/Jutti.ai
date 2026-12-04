import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, expect, it, vi } from 'vitest';
import RestaurantOnboardingPage from '../src/features/auth/RestaurantOnboardingPage';
import { ApplicantGate } from '../src/features/auth/ApplicantGate';
const mocks = vi.hoisted(() => ({
  session: { applicant: true, account: null, revision: 1 },
  get: vi.fn(),
  submit: vi.fn(),
  refresh: vi.fn(),
  signOut: vi.fn(),
  clear: vi.fn(),
}));
vi.mock('../src/features/auth/session', () => ({
  getSession: () => mocks.session,
  subscribeSession: () => () => {},
  applicantAccessToken: () => 'candidate.token',
  refreshRestaurantAccess: mocks.refresh,
  signOut: mocks.signOut,
  clearSession: mocks.clear,
}));
vi.mock('../src/features/auth/restaurantVerificationApi', async (original) => ({
  ...(await original<
    typeof import('../src/features/auth/restaurantVerificationApi')
  >()),
  getVerification: mocks.get,
  submitVerification: mocks.submit,
}));
const pending = {
  request_id: '00000000-0000-4000-8000-000000000001',
  restaurant_name: 'Test Cafe',
  restaurant_address: '1 Example Street',
  state: 'pending_review',
  version: 1,
  submitted_at: '2026-12-03T12:00:00Z',
  reviewed_at: null,
};
function view(path = '/onboarding') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/onboarding" element={<RestaurantOnboardingPage />} />
        <Route
          path="/private"
          element={
            <ApplicantGate>
              <h1>Private data</h1>
            </ApplicantGate>
          }
        />
        <Route path="/login" element={<h1>Login</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  vi.stubEnv('VITE_RESTAURANT_ONBOARDING_ENABLED', 'true');
  mocks.session = { applicant: true, account: null, revision: 1 };
  mocks.get.mockResolvedValue(null);
  mocks.refresh.mockResolvedValue(false);
});
async function fill() {
  const user = userEvent.setup();
  await screen.findByRole('form', { name: 'Restaurant application' });
  await user.type(screen.getByLabelText('Restaurant name'), 'Test Cafe');
  await user.type(
    screen.getByLabelText('Restaurant address'),
    '1 Example Street',
  );
  await user.type(screen.getByLabelText('Your name'), 'Test Applicant');
  await user.type(
    screen.getByLabelText('Contact email'),
    'applicant@example.test',
  );
  await user.type(
    screen.getByLabelText('Your relationship to the restaurant'),
    'Authorized manager',
  );
  return user;
}
it('blocks a candidate from private routes before rendering their children', async () => {
  view('/private');
  expect(await screen.findByRole('form')).toHaveAccessibleName(
    'Restaurant application',
  );
  expect(screen.queryByText('Private data')).not.toBeInTheDocument();
});
it.each([
  ['pending_review', 'being reviewed'],
  ['verified_pending_provisioning', 'Access setup is next'],
  ['rejected', 'not approved'],
])('renders honest state %s without a workspace link', async (state, title) => {
  mocks.get.mockResolvedValue({
    ...pending,
    state,
    ...(state === 'pending_review'
      ? {}
      : { version: 2, reviewed_at: pending.submitted_at }),
  });
  view();
  expect(
    await screen.findByRole('heading', { name: new RegExp(title) }),
  ).toBeInTheDocument();
  expect(screen.queryByRole('form')).not.toBeInTheDocument();
  await userEvent.click(
    screen.getByRole('button', { name: 'Check restaurant access' }),
  );
  expect(
    await screen.findByText(/access is not active yet/),
  ).toBeInTheDocument();
});
it('submits once and displays the separately fetched current status', async () => {
  mocks.submit.mockResolvedValue({});
  view();
  const user = await fill();
  mocks.get.mockResolvedValue(pending);
  await user.click(screen.getByRole('button', { name: 'Submit for review' }));
  expect(
    await screen.findByRole('heading', { name: /being reviewed/ }),
  ).toBeInTheDocument();
  expect(mocks.submit).toHaveBeenCalledTimes(1);
  expect(mocks.submit.mock.calls[0][1]).toMatchObject({
    restaurant_name: 'Test Cafe',
    contact_name: 'Test Applicant',
    contact_email: 'applicant@example.test',
  });
});
it('retries the identical command and payload after an uncertain result', async () => {
  mocks.submit.mockRejectedValue(new Error('Unable to confirm the result.'));
  view();
  const user = await fill();
  await user.click(screen.getByRole('button', { name: 'Submit for review' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Unable to confirm',
  );
  const original = mocks.submit.mock.calls[0][1];
  expect(screen.getByLabelText('Restaurant name')).toBeDisabled();
  await user.click(
    screen.getByRole('button', { name: 'Check application status' }),
  );
  await screen.findByRole('button', { name: 'Retry the same application' });
  expect(screen.getByLabelText('Restaurant name')).toHaveValue('Test Cafe');
  await user.click(
    screen.getByRole('button', { name: 'Retry the same application' }),
  );
  await waitFor(() => expect(mocks.submit).toHaveBeenCalledTimes(2));
  expect(mocks.submit.mock.calls[1][1]).toEqual(original);
});
it('recovers an already committed submission through own-status lookup', async () => {
  mocks.submit.mockRejectedValue(new Error('Unable to confirm the result.'));
  view();
  const user = await fill();
  await user.click(screen.getByRole('button', { name: 'Submit for review' }));
  await screen.findByRole('alert');
  mocks.get.mockResolvedValue(pending);
  await user.click(
    screen.getByRole('button', { name: 'Check application status' }),
  );
  expect(
    await screen.findByRole('heading', { name: /being reviewed/ }),
  ).toBeInTheDocument();
  expect(mocks.submit).toHaveBeenCalledTimes(1);
});
it('offers an explicit retry when the initial status service is unavailable', async () => {
  mocks.get.mockRejectedValueOnce(new Error('Status unavailable.'));
  view();
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Status unavailable',
  );
  expect(screen.queryByRole('form')).not.toBeInTheDocument();
  await userEvent.click(
    screen.getByRole('button', { name: 'Check application status' }),
  );
  expect(await screen.findByRole('form')).toBeInTheDocument();
});
it('clears candidate credentials on a 401 and ignores late results after unmount', async () => {
  const { AccountError } = await import('../src/features/auth/currentUserApi');
  mocks.get.mockRejectedValueOnce(new AccountError('signed-out', 'Expired'));
  const mounted = view();
  await waitFor(() => expect(mocks.clear).toHaveBeenCalledTimes(1));
  mounted.unmount();
  let finish!: (value: typeof pending) => void;
  mocks.get.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const second = view();
  await act(async () => {});
  const signal = mocks.get.mock.calls.at(-1)![1] as AbortSignal;
  second.unmount();
  expect(signal.aborted).toBe(true);
  await act(async () => finish(pending));
  expect(screen.queryByText('Test Cafe')).not.toBeInTheDocument();
});
it('provides sign-out on the applicant screen', async () => {
  view();
  await screen.findByRole('form');
  await userEvent.click(screen.getByRole('button', { name: 'Sign out' }));
  expect(mocks.signOut).toHaveBeenCalledOnce();
});

it('retains the acknowledged application reference if current-status lookup fails', async () => {
  mocks.submit.mockResolvedValue({ request_id: pending.request_id });
  view();
  const user = await fill();
  mocks.get.mockRejectedValue(new Error('Status unavailable.'));
  await user.click(screen.getByRole('button', { name: 'Submit for review' }));
  expect(
    await screen.findByRole('heading', { name: 'Application received' }),
  ).toBeInTheDocument();
  expect(
    screen.getByText('Application reference: ' + pending.request_id),
  ).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('Status unavailable');
});
