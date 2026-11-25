import {
  useState,
  type CSSProperties,
  type FormEvent,
  type ReactNode,
} from 'react';
import { Link } from 'react-router-dom';
import { authSettings, startSignIn } from '../session';
import { useHoverPill } from '../../public/useHoverPill';
import { AppleIcon, ArrowIcon, EyeIcon, GoogleIcon } from './icons';

export type AuthMode = 'login' | 'signup';
type Props = {
  mode: AuthMode;
  onModeChange: (mode: AuthMode) => void;
  isPhone: boolean;
};

const LOCATIONS = [
  ['1', 'Just one'],
  ['2-5', '2 to 5'],
  ['6+', '6 or more'],
] as const;
const INVITATION_REQUEST =
  'Please invite me to JUTTI.AI and link my account to our restaurant. Let me know when I can sign in.';

/**
 * Dark Control Center card: Log in | Sign up, Apple / Google tiles, email form.
 *
 * Behaviour is the old LoginPage / CreateAccountPage: credentials are entered on the
 * Cognito hosted UI, so every sign-in control (Apple, Google, "Log in", "Forgot password?")
 * calls startSignIn(), which redirects there. The flow has no provider hint, so Apple and
 * Google both open the same hosted UI. The email/password fields are layout only and are
 * never read or sent. Without Cognito settings (local dev) the same controls show the
 * "Sign-in is being set up" notice instead. Accounts are created by invitation, so
 * "Create account" shows the invitation request (old /register behaviour).
 */
export function AuthCard({ mode, onModeChange, isPhone }: Props) {
  const enabled = !!authSettings();
  const isSignup = mode === 'signup';
  const [showSetup, setShowSetup] = useState(false);
  const [showInvite, setShowInvite] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [pwShown, setPwShown] = useState(false);
  const [loc, setLoc] = useState<string>('2-5');
  const [copyMessage, setCopyMessage] = useState('');
  const tiles = useHoverPill();

  async function signIn() {
    if (!enabled) {
      setShowSetup(true);
      return;
    }
    setBusy(true);
    setError('');
    try {
      await startSignIn();
    } catch {
      setBusy(false);
      setError(
        'Unable to start sign-in. Please check the configured service and try again.',
      );
    }
  }

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    // The password is never used here: clear it so it does not linger in the page.
    const pass = e.currentTarget.elements.namedItem('password');
    if (pass instanceof HTMLInputElement) pass.value = '';
    if (isSignup) setShowInvite(true);
    else void signIn();
  }

  async function copyRequest() {
    try {
      await navigator.clipboard.writeText(INVITATION_REQUEST);
      setCopyMessage(
        'Copied. Send the request to your restaurant administrator.',
      );
    } catch {
      setCopyMessage(
        'Select the request above and copy it to send to your administrator.',
      );
    }
  }

  const tile = (i: number, label: string, icon: ReactNode) => (
    <button
      type="button"
      aria-label={`Continue with ${label}`}
      disabled={busy}
      onClick={() => void signIn()}
      className="jt-au-mod jt-au-tile"
      {...tiles.itemProps(i)}
    >
      <span
        className={
          tiles.isHovered(i)
            ? 'jt-au-tile__icon is-hovered'
            : 'jt-au-tile__icon'
        }
      >
        {icon}
      </span>
      <span className="jt-au-tile__copy">
        <span className="jt-au-tile__small">Continue with</span>
        <span className="jt-au-tile__big">{label}</span>
      </span>
    </button>
  );

  const footnote = isSignup
    ? isPhone
      ? 'Manager or staff? Ask the owner to invite you.'
      : 'Manager or staff? You don’t need to sign up. Ask the owner to invite you.'
    : 'Manager? Use the invite your owner sent you.';

  return (
    <form
      className="jt-cc jt-au-card"
      aria-label={isSignup ? 'Sign up' : 'Log in'}
      onSubmit={submit}
      noValidate
    >
      <div
        role="group"
        aria-label="Log in or sign up"
        className="jt-au-mod jt-au-seg"
      >
        <span
          aria-hidden="true"
          className="jt-au-seg__ind is-2"
          style={{ '--idx': isSignup ? 1 : 0 } as CSSProperties}
        />
        {(['login', 'signup'] as const).map((m) => (
          <button
            key={m}
            type="button"
            aria-pressed={mode === m}
            onClick={() => onModeChange(m)}
            className={mode === m ? 'jt-au-seg__btn is-on' : 'jt-au-seg__btn'}
          >
            {m === 'login' ? 'Log in' : 'Sign up'}
          </button>
        ))}
      </div>

      <div className="jt-au-tiles" onMouseLeave={tiles.leave}>
        <span
          aria-hidden="true"
          className="jt-au-tiles__pill"
          style={tiles.pillStyle}
        />
        {tile(0, 'Apple', <AppleIcon size={isPhone ? 18 : 20} />)}
        {tile(1, 'Google', <GoogleIcon size={isPhone ? 18 : 20} />)}
      </div>

      <div className="jt-au-mod jt-au-email">
        {!isPhone && (
          <span className="jt-au-email__t">
            {isSignup ? 'Sign up with email' : 'Log in with email'}
          </span>
        )}
        {isSignup && (
          <div className="jt-au-names">
            <div className="jt-au-field">
              <label htmlFor="au-name" className="jt-au-label">
                Your name
              </label>
              <input
                id="au-name"
                type="text"
                autoComplete="name"
                placeholder="Full name"
                className="jt-au-input"
              />
            </div>
            <div className="jt-au-field">
              <label htmlFor="au-biz" className="jt-au-label">
                Restaurant name
              </label>
              <input
                id="au-biz"
                type="text"
                autoComplete="organization"
                placeholder="Business name"
                className="jt-au-input"
              />
            </div>
          </div>
        )}
        <div className="jt-au-field">
          <label htmlFor="au-email" className="jt-au-label">
            Email
          </label>
          <input
            id="au-email"
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            className="jt-au-input"
          />
        </div>
        <div className="jt-au-field">
          <span className="jt-au-pass-row">
            <label htmlFor="au-pass" className="jt-au-label">
              Password
            </label>
            {!isSignup && (
              <button
                type="button"
                className="jt-au-forgot"
                onClick={() => void signIn()}
              >
                {isPhone ? 'Forgot?' : 'Forgot password?'}
              </button>
            )}
          </span>
          <span className="jt-au-pass">
            <input
              id="au-pass"
              name="password"
              type={pwShown ? 'text' : 'password'}
              autoComplete={isSignup ? 'new-password' : 'current-password'}
              placeholder={isSignup ? 'Create a password' : 'Your password'}
              className="jt-au-input jt-au-input--pw"
            />
            <button
              type="button"
              aria-label={pwShown ? 'Hide password' : 'Show password'}
              aria-pressed={pwShown}
              onClick={() => setPwShown(!pwShown)}
              className="jt-au-eye"
            >
              <EyeIcon shown={pwShown} />
            </button>
          </span>
          {isSignup && (
            <span className="jt-au-hint">
              At least 8 characters, with a number or symbol.
            </span>
          )}
        </div>
      </div>

      {isSignup && !isPhone && (
        <fieldset className="jt-au-mod jt-au-locs">
          <legend className="jt-au-locs__legend">Locations</legend>
          <div className="jt-au-locs__seg">
            <span
              aria-hidden="true"
              className="jt-au-seg__ind is-3"
              style={
                {
                  '--idx': LOCATIONS.findIndex(([id]) => id === loc),
                } as CSSProperties
              }
            />
            {LOCATIONS.map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={id === loc}
                onClick={() => setLoc(id)}
                className={
                  id === loc ? 'jt-au-seg__btn is-on' : 'jt-au-seg__btn'
                }
              >
                {label}
              </button>
            ))}
          </div>
        </fieldset>
      )}

      {isSignup ? (
        <label className="jt-au-check jt-au-check--terms">
          <input type="checkbox" />
          <span>I agree to the Terms and Privacy Policy.</span>
        </label>
      ) : (
        <label className="jt-au-check">
          <input type="checkbox" defaultChecked />
          {isPhone ? 'Keep me logged in' : 'Keep me logged in on this device'}
        </label>
      )}

      <button type="submit" className="jt-au-submit" disabled={busy}>
        {busy ? 'Opening sign-in…' : isSignup ? 'Create account' : 'Log in'}
        <ArrowIcon />
      </button>

      {error && (
        <p role="alert" className="jt-au-error">
          {error}
        </p>
      )}
      {showSetup && !isSignup && <SetupNotice />}
      {showInvite && isSignup && (
        <InviteNotice
          message={copyMessage}
          onCopy={() => void copyRequest()}
          onSignIn={() => onModeChange('login')}
        />
      )}

      <p className="jt-au-foot">{footnote}</p>
    </form>
  );
}

/** Old LoginPage "not configured" path, restyled. */
function SetupNotice() {
  return (
    <div role="status" className="jt-au-mod jt-au-notice">
      <strong className="jt-au-notice__t">Sign-in is being set up</strong>
      <p className="jt-au-notice__p">
        What’s needed to connect your account: the team must configure the
        Cognito login address, register the callback and sign-out URLs, and
        enable the backend connection. This browser cannot activate those
        settings.
      </p>
      <div className="jt-au-notice__links">
        <Link to="/dashboard/demo" className="jt-au-notice__link">
          Try the interactive demo instead
        </Link>
        <Link to="/account-demo" className="jt-au-notice__link">
          Try the local account demo
        </Link>
      </div>
    </div>
  );
}

/** Old CreateAccountPage behaviour: accounts are created by invitation. */
function InviteNotice({
  message,
  onCopy,
  onSignIn,
}: {
  message: string;
  onCopy: () => void;
  onSignIn: () => void;
}) {
  return (
    <div className="jt-au-mod jt-au-notice">
      <strong className="jt-au-notice__t">Get an invitation</strong>
      <p className="jt-au-notice__p">
        Your restaurant administrator creates your account and assigns your
        restaurant. Send them this request through your usual team channel.
      </p>
      <blockquote className="jt-au-quote">{INVITATION_REQUEST}</blockquote>
      <div className="jt-au-notice__links">
        <button type="button" onClick={onCopy} className="jt-au-notice__link">
          Copy invitation request
        </button>
        <button type="button" onClick={onSignIn} className="jt-au-notice__link">
          Already invited? Continue to sign in
        </button>
      </div>
      <p role="status" className="jt-au-notice__p">
        {message}
      </p>
    </div>
  );
}
