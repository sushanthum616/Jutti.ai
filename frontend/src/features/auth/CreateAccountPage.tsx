import { AuthWelcome } from './welcome/AuthWelcome';

/**
 * /register: the same welcome screen in "Sign up" mode. Accounts are still created by
 * invitation only, so "Create account" shows the invitation request (see AuthCard).
 */
export default function CreateAccountPage() {
  return <AuthWelcome initialMode="signup" />;
}
