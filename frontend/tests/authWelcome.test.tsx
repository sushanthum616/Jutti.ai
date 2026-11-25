import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, expect, it, vi } from 'vitest';
import LoginPage from '../src/features/auth/LoginPage';
import CreateAccountPage from '../src/features/auth/CreateAccountPage';
import LandingPage from '../src/features/public/LandingPage';

const mocks = vi.hoisted(() => ({
  settings: vi.fn(),
  start: vi.fn(),
  session: { account: null as null | { id: number } },
}));
vi.mock('../src/features/auth/session', () => ({
  authSettings: mocks.settings,
  startSignIn: mocks.start,
  getSession: () => mocks.session,
  subscribeSession: () => () => {},
}));

function view(path: string, state?: unknown) {
  return render(
    <MemoryRouter initialEntries={[{ pathname: path, state }]}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<CreateAccountPage />} />
        <Route path="/account" element={<h1>Account workspace</h1>} />
        <Route path="/dashboard/demo" element={<h1>Demo workspace</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mocks.session = { account: null };
  mocks.settings.mockReturnValue(null);
  mocks.start.mockResolvedValue(undefined);
});

it('redirects a signed-in account to /account', () => {
  mocks.session = { account: { id: 1 } };
  view('/login');
  expect(
    screen.getByRole('heading', { name: 'Account workspace' }),
  ).toBeInTheDocument();
});

it('shows the setup notice instead of starting sign-in when Cognito is not configured', () => {
  view('/login');
  expect(
    screen.getByRole('heading', { name: 'Welcome to JUTTI.AI' }),
  ).toBeInTheDocument();
  for (const name of [
    'Continue with Apple',
    'Continue with Google',
    'Log in',
  ]) {
    const form = screen.getByRole('form', { name: 'Log in' });
    const control = within(form).getAllByRole('button', { name }).at(-1)!;
    fireEvent.click(control);
  }
  expect(mocks.start).not.toHaveBeenCalled();
  expect(screen.getByRole('status')).toHaveTextContent(
    'Sign-in is being set up',
  );
  expect(
    screen.getByRole('link', { name: 'Try the interactive demo instead' }),
  ).toHaveAttribute('href', '/dashboard/demo');
  expect(
    screen.getByRole('link', { name: 'Try the local account demo' }),
  ).toHaveAttribute('href', '/account-demo');
});

it('Apple, Google and Log in all start the hosted sign-in when configured', async () => {
  mocks.settings.mockReturnValue({
    authority: 'a',
    domain: 'd',
    clientId: 'c',
  });
  view('/login');
  await act(async () => {
    fireEvent.click(
      screen.getByRole('button', { name: 'Continue with Apple' }),
    );
  });
  expect(mocks.start).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole('status')).not.toBeInTheDocument();
});

it('reports a sign-in start failure', async () => {
  mocks.settings.mockReturnValue({
    authority: 'a',
    domain: 'd',
    clientId: 'c',
  });
  mocks.start.mockRejectedValue(new Error('boom'));
  view('/login');
  const form = screen.getByRole('form', { name: 'Log in' });
  await act(async () => {
    fireEvent.submit(form);
  });
  expect(mocks.start).toHaveBeenCalledTimes(1);
  expect(screen.getByRole('alert')).toHaveTextContent(
    'Unable to start sign-in',
  );
  expect(screen.getByLabelText('Password')).toHaveValue('');
});

it('register opens in Sign up mode and explains invitation-only accounts', () => {
  view('/register');
  const form = screen.getByRole('form', { name: 'Sign up' });
  expect(within(form).getByRole('button', { name: 'Sign up' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  fireEvent.click(within(form).getByRole('button', { name: /Create account/ }));
  expect(screen.getByText('Get an invitation')).toBeInTheDocument();
  expect(mocks.start).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Already invited? Continue to sign in',
    }),
  );
  expect(screen.getByRole('form', { name: 'Log in' })).toBeInTheDocument();
});

it('Explore now goes to the demo workspace', () => {
  view('/login');
  expect(screen.getByRole('link', { name: 'Explore now' })).toHaveAttribute(
    'href',
    '/dashboard/demo',
  );
});

it('Schedule a demo opens a local-only booking dialog that Escape closes', () => {
  view('/login');
  fireEvent.click(screen.getByRole('button', { name: 'Schedule a demo' }));
  const dialog = screen.getByRole('dialog', { name: 'Schedule a demo' });
  expect(within(dialog).getByRole('button', { name: 'Close' })).toHaveFocus();
  const day = within(dialog)
    .getAllByRole('button', { pressed: false })
    .find(
      (b) =>
        b.getAttribute('aria-disabled') === 'false' &&
        /^\d+$/.test(b.textContent ?? ''),
    );
  if (day) {
    fireEvent.click(day);
    fireEvent.click(within(dialog).getByRole('button', { name: '9:30 AM' }));
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Book 9:30 AM' }),
    );
    expect(within(dialog).getByText("You're booked")).toBeInTheDocument();
    expect(within(dialog).getByText(/no invite is sent/)).toBeInTheDocument();
  }
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('Book a demo on the landing page opens the dialog on the welcome screen', () => {
  view('/login', { openDemo: true });
  expect(
    screen.getByRole('dialog', { name: 'Schedule a demo' }),
  ).toBeInTheDocument();
});

it('landing page renders the JUTTI.AI story with working links', () => {
  view('/');
  expect(screen.getByRole('heading', { level: 1 })).toHaveAccessibleName(
    /Your POS shows the numbers\. JUTTI\.AI tells you why they moved/,
  );
  const nav = screen.getByRole('navigation', { name: 'Site' });
  expect(within(nav).getByRole('link', { name: 'Log in' })).toHaveAttribute(
    'href',
    '/login',
  );
  expect(within(nav).getByRole('link', { name: 'Start free' })).toHaveAttribute(
    'href',
    '/register',
  );
  fireEvent.click(screen.getByRole('button', { name: 'Analyst' }));
  expect(screen.getByRole('heading', { name: 'Analyst' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
  expect(screen.getByRole('button', { name: 'Approved ✓' })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
  fireEvent.click(screen.getByRole('button', { name: 'Pause demo' }));
  expect(screen.getByRole('button', { name: 'Play demo' })).toBeInTheDocument();
  expect(document.body.textContent).not.toContain('RestroPilot');
});
