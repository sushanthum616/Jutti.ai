import {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type FormEvent,
} from 'react';
import { Link, Navigate } from 'react-router-dom';
import { JuttiRoot } from '../../jutti';
import { AccountError } from './currentUserApi';
import {
  applicantAccessToken,
  clearSession,
  getSession,
  refreshRestaurantAccess,
  signOut,
  subscribeSession,
} from './session';
import {
  getVerification,
  onboardingEnabled,
  submitVerification,
  verificationInputSchema,
  VerificationError,
  type VerificationInput,
  type VerificationStatus,
} from './restaurantVerificationApi';
import './onboarding.css';

const states = {
  pending_review: {
    title: 'Your restaurant application is being reviewed',
    copy: 'We will check the business and your authority to represent it. Restaurant information stays private while we review your application.',
  },
  verified_pending_provisioning: {
    title: 'Restaurant verified. Access setup is next.',
    copy: 'Your application passed review. The team must finish your account connection and activate access before you can open the restaurant workspace.',
  },
  rejected: {
    title: 'Your application was not approved',
    copy: 'Restaurant access has not been granted. Contact the team if you believe the submitted information needs another review.',
  },
};
export default function RestaurantOnboardingPage() {
  const session = useSyncExternalStore(subscribeSession, getSession);
  const [status, setStatus] = useState<VerificationStatus | null | undefined>();
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState<VerificationInput | null>(null);
  const [receipt, setReceipt] = useState<{ request_id: string } | null>(null);
  const received = receipt !== null;
  const active = useRef<AbortController | null>(null);
  const alive = useRef(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    alive.current = true;
    const controller = new AbortController();
    active.current = controller;
    if (session.applicant && onboardingEnabled()) {
      void Promise.resolve()
        .then(() => getVerification(applicantAccessToken(), controller.signal))
        .then((result) => {
          if (!controller.signal.aborted) {
            setStatus(result);
            setError('');
          }
        })
        .catch((failure: unknown) => {
          if (controller.signal.aborted) return;
          if (failure instanceof AccountError && failure.kind === 'signed-out')
            clearSession();
          else
            setError(
              failure instanceof Error
                ? failure.message
                : 'Unable to read your application status.',
            );
        });
    }
    return () => {
      alive.current = false;
      controller.abort();
      active.current?.abort();
    };
  }, [session.revision, session.applicant, reload]);

  if (session.account) return <Navigate to="/account" replace />;
  if (!onboardingEnabled() || !session.applicant)
    return (
      <JuttiRoot canvas>
        <main className="jt-onboard">
          <section className="jt-onboard__card mg">
            <h1>Apply for restaurant access</h1>
            <p>
              Sign in first. Restaurant access is granted only after review and
              account setup.
            </p>
            <Link to="/login">Go to sign in</Link>
          </section>
        </main>
      </JuttiRoot>
    );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const result = attempt
      ? { success: true as const, data: attempt }
      : verificationInputSchema.safeParse({
          command_ref: crypto.randomUUID(),
          restaurant_name: data.get('restaurant_name'),
          restaurant_address: data.get('restaurant_address'),
          contact_name: data.get('contact_name'),
          contact_email: data.get('contact_email'),
          relationship: data.get('relationship'),
        });
    if (!result.success) {
      setError('Please complete all fields with valid details.');
      return;
    }
    const input = result.data;
    setAttempt(input);
    setBusy(true);
    setError('');
    setNotice('');
    const controller = new AbortController();
    active.current = controller;
    try {
      const acknowledgement = await submitVerification(
        applicantAccessToken(),
        input,
        controller.signal,
      );
      if (!alive.current || controller.signal.aborted) return;
      setReceipt(acknowledgement);
      const current = await getVerification(
        applicantAccessToken(),
        controller.signal,
      );
      if (alive.current && !controller.signal.aborted) {
        setStatus(current);
        if (!current)
          setNotice(
            'Your submission was acknowledged. Check status again to confirm the current review stage.',
          );
      }
    } catch (failure) {
      if (!alive.current || controller.signal.aborted) return;
      if (failure instanceof AccountError && failure.kind === 'signed-out')
        clearSession();
      else {
        setError(
          failure instanceof Error
            ? failure.message
            : 'Unable to confirm the submission.',
        );
        // Only definite input rejection allows a new payload/command. An uncertain
        // result retains the exact original payload and command for safe recovery.
        if (
          failure instanceof VerificationError &&
          [413, 422].includes(failure.status)
        )
          setAttempt(null);
      }
    } finally {
      if (alive.current && !controller.signal.aborted) setBusy(false);
    }
  }

  async function checkAccess() {
    if (busy) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const enabled = await refreshRestaurantAccess();
      if (alive.current && !enabled)
        setNotice(
          'Restaurant access is not active yet. The team must complete account setup before your workspace opens.',
        );
    } catch (failure) {
      if (alive.current)
        setError(
          failure instanceof Error
            ? failure.message
            : 'Unable to check access.',
        );
    } finally {
      if (alive.current) setBusy(false);
    }
  }
  return (
    <JuttiRoot canvas>
      <main className="jt-onboard">
        <section
          className="jt-onboard__card mg"
          aria-labelledby="onboard-title"
        >
          <header className="jt-onboard__head">
            <Link to="/">JUTTI.AI</Link>
            <button type="button" onClick={signOut}>
              Sign out
            </button>
          </header>
          <p className="jt-onboard__eyebrow">Restaurant access</p>
          <h1 id="onboard-title">
            {status
              ? states[status.state].title
              : received
                ? 'Application received'
                : 'Connect your restaurant'}
          </h1>
          <p>
            {status
              ? states[status.state].copy
              : 'Tell us which restaurant you represent. We verify the business and your authority before granting access to its information.'}
          </p>
          <ol className="jt-onboard__steps" aria-label="Access steps">
            <li>Sign in</li>
            <li>Restaurant review</li>
            <li>Account setup</li>
            <li>Workspace access</li>
          </ol>
          {error && (
            <p role="alert" className="jt-onboard__error">
              {error}
            </p>
          )}
          {notice && <p role="status">{notice}</p>}
          {status === undefined && !error && (
            <p role="status">Checking your application…</p>
          )}
          {!status && receipt && (
            <p className="jt-onboard__small">
              Application reference: {receipt.request_id}
            </p>
          )}
          {status && (
            <div className="jt-onboard__status">
              <h2>{status.restaurant_name}</h2>
              <p>{status.restaurant_address}</p>
              <p className="jt-onboard__small">
                Application reference: {status.request_id}
              </p>
              <p className="jt-onboard__small">
                Submitted {new Date(status.submitted_at).toLocaleDateString()}.
                Verification does not activate restaurant access.
              </p>
            </div>
          )}
          {status === null && !received && (
            <form
              onSubmit={(event) => void submit(event)}
              aria-label="Restaurant application"
            >
              <fieldset disabled={busy || attempt !== null}>
                <label>
                  Restaurant name
                  <input
                    name="restaurant_name"
                    defaultValue={attempt?.restaurant_name ?? ''}
                    required
                    maxLength={150}
                    autoComplete="organization"
                  />
                </label>
                <label>
                  Restaurant address
                  <textarea
                    name="restaurant_address"
                    defaultValue={attempt?.restaurant_address ?? ''}
                    required
                    maxLength={500}
                    autoComplete="street-address"
                    rows={3}
                  />
                </label>
                <div className="jt-onboard__fields">
                  <label>
                    Your name
                    <input
                      name="contact_name"
                      defaultValue={attempt?.contact_name ?? ''}
                      required
                      maxLength={150}
                      autoComplete="name"
                    />
                  </label>
                  <label>
                    Contact email
                    <input
                      name="contact_email"
                      defaultValue={attempt?.contact_email ?? ''}
                      type="email"
                      required
                      maxLength={254}
                      autoComplete="email"
                    />
                  </label>
                </div>
                <label>
                  Your relationship to the restaurant
                  <textarea
                    name="relationship"
                    defaultValue={attempt?.relationship ?? ''}
                    required
                    maxLength={300}
                    placeholder="For example, owner or authorized manager"
                    rows={2}
                  />
                </label>
              </fieldset>
              {attempt && (
                <p className="jt-onboard__small">
                  Your original application is retained for retry. Check status
                  if the previous response was interrupted.
                </p>
              )}
              <button
                type="submit"
                className="jt-onboard__primary"
                disabled={busy}
              >
                {busy
                  ? 'Submitting…'
                  : attempt
                    ? 'Retry the same application'
                    : 'Submit for review'}
              </button>
            </form>
          )}
          <div className="jt-onboard__actions">
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setError('');
                setStatus(undefined);
                setReload((value) => value + 1);
              }}
            >
              Check application status
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void checkAccess()}
            >
              Check restaurant access
            </button>
          </div>
          <p className="jt-onboard__small">
            Only submit information you are authorized to share. Do not include
            passwords, POS access tokens or payment details. Applications cannot
            currently be edited after submission.
          </p>
        </section>
      </main>
    </JuttiRoot>
  );
}
