import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, expect, it, vi } from 'vitest';
import LoginPage from '../src/features/auth/LoginPage';
import CreateAccountPage from '../src/features/auth/CreateAccountPage';
const mocks = vi.hoisted(() => ({
  login: vi.fn(),
  signup: vi.fn(),
  session: { account: null, revision: 1 },
}));
vi.mock('../src/features/auth/session', () => ({
  authSettings: () => ({ domain: 'https://test.example' }),
  getSession: () => mocks.session,
  subscribeSession: () => () => {},
  startSignIn: mocks.login,
  startSignUp: mocks.signup,
}));
beforeEach(() => {
  vi.clearAllMocks();
  vi.stubEnv('VITE_RESTAURANT_ONBOARDING_ENABLED', 'true');
  vi.stubEnv('VITE_COGNITO_SELF_REGISTRATION_ENABLED', 'true');
});
function view() {
  return render(
    <MemoryRouter initialEntries={['/login']}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<CreateAccountPage />} />
      </Routes>
    </MemoryRouter>,
  );
}
it('offers provider sign-in without collecting layout-only credentials', async () => {
  view();
  expect(screen.queryByLabelText('Password')).not.toBeInTheDocument();
  expect(screen.queryByLabelText('Email')).not.toBeInTheDocument();
  await userEvent.click(
    screen.getByRole('button', { name: 'Continue to secure sign-in' }),
  );
  expect(mocks.login).toHaveBeenCalledOnce();
});
it('connects the normal login signup link to actual registration', async () => {
  view();
  await userEvent.click(
    screen.getByRole('link', { name: 'Sign up for restaurant access' }),
  );
  expect(
    screen.getByRole('heading', { name: 'Bring your restaurant to JUTTI.AI' }),
  ).toBeInTheDocument();
  await userEvent.click(
    screen.getByRole('button', { name: 'Create a secure login' }),
  );
  expect(mocks.signup).toHaveBeenCalledOnce();
});
it('honestly keeps new-login creation invitation-only while self-registration is off', async () => {
  vi.stubEnv('VITE_COGNITO_SELF_REGISTRATION_ENABLED', 'false');
  view();
  await userEvent.click(
    screen.getByRole('link', { name: 'Sign up for restaurant access' }),
  );
  expect(screen.getByText(/currently invitation-only/)).toBeInTheDocument();
  expect(
    screen.queryByRole('button', { name: 'Create a secure login' }),
  ).not.toBeInTheDocument();
});
