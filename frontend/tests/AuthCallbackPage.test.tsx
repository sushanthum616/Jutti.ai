import { StrictMode } from 'react';
import { act, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, expect, it, vi } from 'vitest';
import AuthCallbackPage from '../src/features/auth/AuthCallbackPage';

const mocks = vi.hoisted(() => ({
  complete: vi.fn(),
  cancel: vi.fn(),
}));
vi.mock('../src/features/auth/session', () => ({
  completeSignIn: mocks.complete,
  cancelSignInCallback: mocks.cancel,
}));
function deferred() {
  let resolve!: () => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<void>((done, fail) => {
    resolve = done;
    reject = fail;
  });
  return { promise, resolve, reject };
}
function view() {
  return render(
    <StrictMode>
      <MemoryRouter initialEntries={['/auth/callback']}>
        <Routes>
          <Route path="/auth/callback" element={<AuthCallbackPage />} />
          <Route path="/account" element={<h1>Account workspace</h1>} />
          <Route path="/onboarding" element={<h1>Restaurant application</h1>} />
          <Route path="/login" element={<h1>Sign in</h1>} />
        </Routes>
      </MemoryRouter>
    </StrictMode>,
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  window.history.replaceState(
    {},
    '',
    '/auth/callback?code=synthetic-code&state=synthetic-state#synthetic-fragment',
  );
});
it('reuses the full callback URL during StrictMode replay and navigates to account', async () => {
  const pending = deferred();
  mocks.complete.mockReturnValue(pending.promise);
  const original = window.location.href;
  view();
  expect(mocks.complete.mock.calls).toEqual([[original], [original]]);
  expect(window.location.pathname).toBe('/auth/callback');
  expect(window.location.search).toBe('');
  expect(window.location.hash).toBe('');
  expect(screen.getByRole('status')).toHaveTextContent(
    'Verifying your account',
  );
  await act(async () => {});
  expect(mocks.cancel).not.toHaveBeenCalled();
  await act(async () => {
    pending.resolve();
  });
  expect(
    screen.getByRole('heading', { name: 'Account workspace' }),
  ).toBeInTheDocument();
  expect(mocks.cancel).not.toHaveBeenCalled();
});
it('scrubs callback details immediately and displays the sanitized session error', async () => {
  const pending = deferred();
  mocks.complete.mockReturnValue(pending.promise);
  const original = window.location.href;
  view();
  expect(window.location.href).not.toContain('synthetic-');
  expect(mocks.complete.mock.calls).toEqual([[original], [original]]);
  await act(async () => {
    pending.reject(
      new Error('Sign-in could not be completed. Please start again.'),
    );
  });
  expect(screen.getByRole('alert')).toHaveTextContent(
    'Sign-in could not be completed. Please start again.',
  );
  expect(document.body.textContent).not.toContain('synthetic-');
  expect(
    screen.getByRole('link', { name: 'Start sign-in again' }),
  ).toHaveAttribute('href', '/login');
  expect(window.location.search).toBe('');
  expect(window.location.hash).toBe('');
});
it('clears a pending sign-in on true unmount while ignoring its late success', async () => {
  const pending = deferred();
  mocks.complete.mockReturnValue(pending.promise);
  const mounted = view();
  await act(async () => {});
  expect(mocks.cancel).not.toHaveBeenCalled();
  mounted.unmount();
  await act(async () => {});
  expect(mocks.cancel).toHaveBeenCalledTimes(1);
  expect(mocks.cancel).toHaveBeenCalledWith(pending.promise);
  await act(async () => {
    pending.resolve();
  });
  expect(
    screen.queryByRole('heading', { name: 'Account workspace' }),
  ).not.toBeInTheDocument();
});
it('does not cancel after an unrelated callback has already failed', async () => {
  const pending = deferred();
  mocks.complete.mockReturnValue(pending.promise);
  const mounted = view();
  await act(async () =>
    pending.reject(new Error('Sign-in could not be completed.')),
  );
  expect(screen.getByRole('alert')).toBeInTheDocument();
  mounted.unmount();
  await act(async () => {});
  expect(mocks.cancel).not.toHaveBeenCalled();
});

it('routes an applicant to onboarding instead of the restaurant workspace', async () => {
  mocks.complete.mockResolvedValue(null);
  view();
  expect(
    await screen.findByRole('heading', { name: 'Restaurant application' }),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole('heading', { name: 'Account workspace' }),
  ).not.toBeInTheDocument();
});
