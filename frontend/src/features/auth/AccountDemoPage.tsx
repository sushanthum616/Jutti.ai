import { useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { JuttiRoot } from '../../jutti';
import { Icon } from '../../jutti/app';
import PublicHeader from '../public/PublicHeader';
import '../finance/page-kit.css';
import './account-demo.css';

const STORE = 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z';
const MAIL = 'M4 6h16v12H4zM4 7l8 6 8-6';
const CHECK = 'M5 12.5l4.5 4.5L19 7';
const KEY = 'M6 11h12v9H6zM9 11V8a3 3 0 0 1 6 0v3';
const ARROW = 'M5 12h14M13 6l6 6-6 6';

type Account = {
  name: string;
  restaurant: string;
  email: string;
  digest: string;
  verified: boolean;
};
type Stage = 'signin' | 'signup' | 'verify' | 'reset' | 'workspace';
type Challenge = {
  email: string;
  code: string;
  expires: number;
  purpose: 'verify' | 'reset';
};
const validDemoPassword = (value: string) =>
  value.length >= 8 &&
  value.length <= 128 &&
  /[a-z]/.test(value) &&
  /[A-Z]/.test(value) &&
  /[0-9]/.test(value);
const passwordDigest = async (email: string, password: string) =>
  Array.from(
    new Uint8Array(
      await crypto.subtle.digest(
        'SHA-256',
        new TextEncoder().encode(`${email}\0${password}`),
      ),
    ),
    (value) => value.toString(16).padStart(2, '0'),
  ).join('');

/** Isolated interaction simulation: no service, storage, tokens or real authorization. */
export default function AccountDemoPage() {
  const accounts = useRef(new Map<string, Account>());
  const [stage, setStage] = useState<Stage>('signin');
  const [name, setName] = useState('');
  const [restaurant, setRestaurant] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [code, setCode] = useState('');
  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [user, setUser] = useState<Account | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  function move(next: Stage) {
    setStage(next);
    setError('');
    setNotice('');
    setPassword('');
    setConfirm('');
    setCode('');
    setChallenge(null);
    setShow(false);
  }
  function issue(target: string, purpose: Challenge['purpose']) {
    const previous = challenge?.code;
    let value: string;
    do {
      value = String(
        crypto.getRandomValues(new Uint32Array(1))[0] % 1000000,
      ).padStart(6, '0');
    } while (value === previous);
    setChallenge({
      email: target,
      code: value,
      expires: Date.now() + 300000,
      purpose,
    });
    setCode('');
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    setNotice('');
    const key = email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.test$/.test(key)) {
      setError(
        'Use a fictional email ending in .test, such as samir@example.test.',
      );
      return;
    }
    const account = accounts.current.get(key);
    if (stage === 'signup' && (!name.trim() || !restaurant.trim())) {
      setError('Enter a demo name and restaurant name.');
      return;
    }
    const choosingPassword =
      stage === 'signup' || (stage === 'reset' && challenge);
    if (choosingPassword && !validDemoPassword(password)) {
      setError(
        'Use 8–128 characters with an uppercase letter, a lowercase letter and a number.',
      );
      return;
    }
    if (choosingPassword && password !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      if (stage === 'signup') {
        if (account) {
          setError(
            'This demo email already exists. Sign in or reset its password.',
          );
          return;
        }
        accounts.current.set(key, {
          name: name.trim(),
          restaurant: restaurant.trim(),
          email: key,
          digest: await passwordDigest(key, password),
          verified: false,
        });
        setPassword('');
        setConfirm('');
        setStage('verify');
        issue(key, 'verify');
      } else if (stage === 'verify' || (stage === 'reset' && challenge)) {
        if (
          !challenge ||
          challenge.email !== key ||
          !account ||
          challenge.purpose !== (stage === 'verify' ? 'verify' : 'reset')
        ) {
          setError('Start a new verification request.');
          return;
        }
        if (Date.now() >= challenge.expires) {
          setError('This demo code expired. Request a new code.');
          return;
        }
        if (code !== challenge.code) {
          setError('That code does not match. Try the demo code shown below.');
          return;
        }
        if (stage === 'reset')
          account.digest = await passwordDigest(key, password);
        else account.verified = true;
        move('signin');
        setNotice(
          stage === 'reset'
            ? 'Demo password updated. Sign in with your new password.'
            : 'Demo email verified. You can now sign in.',
        );
      } else if (stage === 'reset') {
        if (!account) {
          setError(
            'No account exists in this demo tab. Create a demo account first.',
          );
          return;
        }
        issue(key, 'reset');
        setNotice('A reset code is shown below. No email was sent.');
      } else {
        if (
          !account ||
          account.digest !== (await passwordDigest(key, password))
        ) {
          setError('The demo email or password is incorrect.');
          return;
        }
        setPassword('');
        if (!account.verified) {
          setStage('verify');
          issue(key, 'verify');
          return;
        }
        setUser(account);
        setStage('workspace');
      }
    } catch {
      setError(
        'The local demo could not complete this step. Try again in a supported browser.',
      );
    } finally {
      setBusy(false);
    }
  }
  const needsPassword =
    stage === 'signup' ||
    stage === 'signin' ||
    (stage === 'reset' && challenge !== null);
  const heading = {
    signin: 'Welcome back.',
    signup: 'Make yourself at home.',
    verify: 'Check your demo code.',
    reset: 'A fresh start.',
    workspace: `Welcome, ${user?.name ?? ''}.`,
  }[stage];
  return (
    <JuttiRoot canvas className="account-demo-page">
      <a className="account-demo-skip" href="#account-demo">
        Skip to account demo
      </a>
      <PublicHeader />
      <main id="account-demo" className="account-demo-main">
        <aside className="account-demo-story">
          <span className="eyebrow">TRY THE ACCOUNT EXPERIENCE</span>
          <h2>
            Your people.
            <br />
            Your restaurant.
            <br />
            <span>Your JUTTI.AI.</span>
          </h2>
          <p>
            Walk through the experience from a new account to your own sample
            workspace.
          </p>
          <ol>
            <li>
              <Icon d={STORE} size={18} />
              Create a fictional profile
            </li>
            <li>
              <Icon d={MAIL} size={18} />
              Confirm a simulated code
            </li>
            <li>
              <Icon d={CHECK} size={18} strokeWidth={2.2} />
              Sign in to your demo workspace
            </li>
          </ol>
          <div className="account-demo-warning">
            <strong>Local simulation only</strong>
            <p>
              Use a made-up .test email and a password you do not use elsewhere.
              Codes appear on screen; no email is sent. Accounts disappear when
              you leave this page or reload. This does not secure or access real
              restaurant data.
            </p>
          </div>
        </aside>
        <section
          className="account-demo-card"
          aria-labelledby="account-heading"
        >
          <span className="account-demo-icon">
            <Icon d={KEY} size={22} strokeWidth={2} color="#F3C969" />
          </span>
          <p className="eyebrow">DEMO ACCOUNT · NOT REAL SIGN-IN</p>
          <h1 id="account-heading">{heading}</h1>
          {stage === 'workspace' && user ? (
            <>
              <p className="account-demo-intro">
                Your personal sample workspace is ready.
              </p>
              <dl className="account-demo-profile">
                <div>
                  <dt>Demo restaurant</dt>
                  <dd>{user.restaurant}</dd>
                </div>
                <div>
                  <dt>Profile</dt>
                  <dd>{user.name}</dd>
                </div>
                <div>
                  <dt>Verified demo email</dt>
                  <dd>{user.email}</dd>
                </div>
              </dl>
              <div className="account-demo-sample">
                <span>Illustrative completed orders</span>
                <strong>12</strong>
                <small>Sample content, not restaurant records.</small>
              </div>
              <p>
                Real account permissions, restaurant assignment and persistent
                data require the production authentication service.
              </p>
              <button
                className="jt-pk-btn jt-pk-btn--gloss"
                onClick={() => {
                  setUser(null);
                  move('signin');
                }}
              >
                Sign out of demo
              </button>
              <Link className="text-link" to="/dashboard/demo">
                Explore the shared dashboard demo
              </Link>
            </>
          ) : (
            <>
              {['signin', 'signup'].includes(stage) && (
                <div className="account-demo-switch">
                  <button
                    aria-pressed={stage === 'signin'}
                    disabled={busy}
                    onClick={() => move('signin')}
                  >
                    Sign in
                  </button>
                  <button
                    aria-pressed={stage === 'signup'}
                    disabled={busy}
                    onClick={() => move('signup')}
                  >
                    Create account
                  </button>
                </div>
              )}
              {notice && (
                <p className="account-demo-notice" role="status">
                  {notice}
                </p>
              )}
              <form onSubmit={submit}>
                <fieldset disabled={busy}>
                  {stage === 'signup' && (
                    <>
                      <label>
                        Your demo name
                        <input
                          required
                          maxLength={80}
                          value={name}
                          onChange={(event) => setName(event.target.value)}
                          autoComplete="off"
                        />
                      </label>
                      <label>
                        Demo restaurant name
                        <input
                          required
                          maxLength={100}
                          value={restaurant}
                          onChange={(event) =>
                            setRestaurant(event.target.value)
                          }
                          autoComplete="off"
                        />
                      </label>
                    </>
                  )}
                  <label>
                    Demo email
                    <input
                      type="email"
                      required
                      maxLength={254}
                      placeholder="samir@example.test"
                      value={email}
                      readOnly={stage === 'verify' || challenge !== null}
                      onChange={(event) => setEmail(event.target.value)}
                      autoComplete="off"
                    />
                  </label>
                  {needsPassword && (
                    <>
                      <label>
                        {stage === 'reset'
                          ? 'New demo password'
                          : 'Demo password'}
                        <input
                          type={show ? 'text' : 'password'}
                          required
                          maxLength={128}
                          value={password}
                          onChange={(event) => setPassword(event.target.value)}
                          autoComplete="off"
                          aria-describedby="demo-password-help"
                        />
                      </label>
                      <p id="demo-password-help" className="account-demo-help">
                        Demo rule: 8–128 characters, uppercase, lowercase and a
                        number. Never reuse a real password.
                      </p>
                      <button
                        className="text-link account-demo-show"
                        type="button"
                        aria-pressed={show}
                        onClick={() => setShow(!show)}
                      >
                        {show ? 'Hide password' : 'Show password'}
                      </button>
                    </>
                  )}
                  {(stage === 'signup' || (stage === 'reset' && challenge)) && (
                    <label>
                      Confirm demo password
                      <input
                        type={show ? 'text' : 'password'}
                        required
                        maxLength={128}
                        value={confirm}
                        onChange={(event) => setConfirm(event.target.value)}
                        autoComplete="off"
                      />
                    </label>
                  )}
                  {challenge && (
                    <>
                      <label>
                        Verification code
                        <input
                          required
                          inputMode="numeric"
                          pattern="[0-9]{6}"
                          maxLength={6}
                          value={code}
                          onChange={(event) => setCode(event.target.value)}
                          autoComplete="off"
                        />
                      </label>
                      <div className="account-demo-code">
                        <strong>
                          Simulated code:{' '}
                          <output aria-label="Simulated verification code">
                            {challenge.code}
                          </output>
                        </strong>
                        <p>Valid for 5 minutes. No email was sent.</p>
                        <button
                          type="button"
                          className="text-link"
                          onClick={() => {
                            issue(challenge.email, challenge.purpose);
                            setError('');
                            setNotice(
                              'A new demo code is ready. The previous code no longer works.',
                            );
                          }}
                        >
                          Request a new code
                        </button>
                      </div>
                    </>
                  )}
                  {error && (
                    <p role="alert" className="account-demo-error">
                      {error}
                    </p>
                  )}
                  <button
                    type="submit"
                    className="jt-pk-btn jt-pk-btn--gloss account-demo-submit"
                  >
                    {busy
                      ? 'Please wait…'
                      : stage === 'signup'
                        ? 'Create demo account'
                        : stage === 'verify'
                          ? 'Verify demo email'
                          : stage === 'reset'
                            ? challenge
                              ? 'Update demo password'
                              : 'Get demo reset code'
                            : 'Sign in to demo'}
                    <Icon d={ARROW} size={16} strokeWidth={2} />
                  </button>
                </fieldset>
              </form>
              {stage === 'signin' ? (
                <button
                  className="text-link"
                  disabled={busy}
                  onClick={() => move('reset')}
                >
                  Forgot demo password?
                </button>
              ) : (
                <button
                  className="text-link"
                  disabled={busy}
                  onClick={() => move('signin')}
                >
                  Back to demo sign in
                </button>
              )}
            </>
          )}
          <Link className="account-demo-back" to="/login">
            Back to real sign-in availability
          </Link>
        </section>
      </main>
    </JuttiRoot>
  );
}
