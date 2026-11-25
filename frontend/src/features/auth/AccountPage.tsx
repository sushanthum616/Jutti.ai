import { useCallback, useSyncExternalStore } from 'react';
import { Link } from 'react-router-dom';
import { ThinkingDots } from '../../jutti';
import {
  Icon,
  NotificationBell,
  PageHeader,
  PhoneHeader,
} from '../../jutti/app';
import { getSession, subscribeSession, signOut } from './session';
import type { CurrentUser } from './currentUserApi';
import { getSignedInLowStock } from '../inventory/reportApi';
import { useResource } from '../../hooks/useResource';
import '../finance/page-kit.css';
import './account.css';

const LOCK = 'M6 11h12v9H6zM9 11V8a3 3 0 0 1 6 0v3';
const SIGN_OUT = 'M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10';
const TEAM =
  'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21a7 7 0 0 1 14 0M17 8v6M14 11h6';
const ROLE_LABEL = { owner: 'Owner', manager: 'Manager', staff: 'Staff' };

const initials = (name: string) =>
  name
    .split(' ')
    .filter(Boolean)
    .map((w) => w[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();

/** Owner/manager stock summary: GET /restaurants/{id}/inventory/low-stock (signed in). */
function StockOverview({ restaurantId }: { restaurantId: number }) {
  const load = useCallback(
    (signal: AbortSignal) => getSignedInLowStock(restaurantId, signal),
    [restaurantId],
  );
  const { data, loading, error, retry } = useResource(load);
  const count = (status: string) =>
    data ? data.ingredients.filter((row) => row.status === status).length : 0;
  const stats = data
    ? [
        {
          label: 'Recorded ingredients',
          value: data.ingredients.length,
          tone: '',
        },
        {
          label: 'At or below threshold',
          value: count('low_stock'),
          tone: 'bad',
        },
        { label: 'Unknown stock', value: count('unknown_stock'), tone: 'warn' },
      ]
    : [];
  return (
    <section
      className="jt-ac-card jt-pk-card mg"
      aria-labelledby="ac-stock"
      style={{ animationDelay: '0.4s' }}
    >
      <div className="jt-ac-card__head">
        <h2 id="ac-stock" className="jt-ac-h2">
          Inventory overview
        </h2>
      </div>
      {loading ? <ThinkingDots label="Reading stock levels…" /> : null}
      {error ? (
        <div role="alert" className="jt-ac-alert">
          <span>{error}</span>
          <button
            type="button"
            className="jt-pk-btn jt-pk-btn--small-glass"
            onClick={retry}
          >
            Try again
          </button>
        </div>
      ) : null}
      {data && data.ingredients.length > 0 ? (
        <dl className="jt-ac-dl">
          {stats.map((s) => (
            <div key={s.label} className="jt-ac-stat">
              <dt>{s.label}</dt>
              <dd>
                <span
                  className={
                    s.tone ? `jt-ac-num jt-ac-num--${s.tone}` : 'jt-ac-num'
                  }
                >
                  {s.value}
                </span>
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {data && data.ingredients.length === 0 ? (
        <p className="jt-ac-dashed">
          No ingredients are recorded for this restaurant.
        </p>
      ) : null}
      <div className="jt-pk-row jt-pk-row--8">
        <Link
          to="/inventory/reports"
          className="jt-pk-btn jt-pk-btn--small-glass"
        >
          Open inventory reports
        </Link>
      </div>
    </section>
  );
}

function Profile({ account }: { account: CurrentUser }) {
  const { user } = account;
  return (
    <section
      className="jt-ac-card jt-pk-card mg"
      aria-labelledby="ac-profile"
      style={{ animationDelay: '0.25s' }}
    >
      <div className="jt-ac-profile">
        <span aria-hidden="true" className="jt-ac-avatar">
          {initials(user.name)}
        </span>
        <div className="jt-ac-profile__text">
          <h2 id="ac-profile" className="jt-ac-name">
            {user.name}
          </h2>
          <span className="jt-ac-sub">Signed in as {user.name}</span>
          <span className="jt-pk-row">
            <span className="jt-ac-role">{ROLE_LABEL[user.role]}</span>
            <span className="jt-pk-chip">User ID {user.id}</span>
          </span>
        </div>
      </div>
      <div className="jt-ac-section">
        <div className="jt-ac-section__head">
          <h3 className="jt-ac-h3">Session</h3>
          <span className="jt-ac-small">This device only</span>
        </div>
        <p className="jt-ac-inner">
          We check your restaurant membership each time you sign in. Reloading
          the page asks you to sign in again.
        </p>
      </div>
    </section>
  );
}

function Team({ account }: { account: CurrentUser }) {
  return (
    <section
      className="jt-ac-card jt-pk-card mg"
      aria-labelledby="ac-team"
      style={{ animationDelay: '0.35s' }}
    >
      <div className="jt-ac-card__head">
        <div className="jt-ac-titles">
          <h2 id="ac-team" className="jt-ac-h2">
            Team
          </h2>
          <span className="jt-ac-sub">
            {account.user.name} · {ROLE_LABEL[account.user.role]}
          </span>
        </div>
      </div>
      <div className="jt-ac-empty">
        <span className="jt-ac-empty__icon">
          <Icon d={TEAM} size={18} strokeWidth={1.8} color="#3A3B40" />
        </span>
        <span className="jt-ac-empty__text">
          <span className="jt-ac-empty__title">
            Team management isn’t available yet.
          </span>
          <span className="jt-ac-sub">
            Inviting teammates and changing roles need a backend endpoint that
            doesn’t exist yet.
          </span>
        </span>
      </div>
    </section>
  );
}

function Business({ account }: { account: CurrentUser }) {
  const { restaurant } = account;
  return (
    <section
      className="jt-ac-card jt-ac-card--side jt-pk-card mg"
      aria-labelledby="ac-biz"
      style={{ animationDelay: '0.3s' }}
    >
      <div className="jt-ac-card__head">
        <h2 id="ac-biz" className="jt-ac-h2">
          Business
        </h2>
        <span className="jt-ac-id">ID {restaurant.id}</span>
      </div>
      <span className="jt-ac-biz">{restaurant.name}</span>
      <dl className="jt-ac-dl">
        <div className="jt-ac-fact">
          <dt>Restaurant ID</dt>
          <dd className="jt-ac-mono">{restaurant.id}</dd>
        </div>
        <div className="jt-ac-fact">
          <dt>Currency</dt>
          <dd className="jt-ac-mono">{restaurant.currency}</dd>
        </div>
        <div className="jt-ac-fact">
          <dt>Time zone</dt>
          <dd className="jt-ac-mono">{restaurant.timezone}</dd>
        </div>
      </dl>
    </section>
  );
}

function SignedOut() {
  return (
    <section
      className="jt-ac-signedout jt-pk-card mg"
      aria-label="Sign in required"
    >
      <span className="jt-ac-lock">
        <Icon d={LOCK} size={24} strokeWidth={2} color="#F3C969" />
      </span>
      <h2 className="jt-ac-signedout__title">Sign in to see your account</h2>
      <p className="jt-ac-signedout__copy">
        Please sign in to verify your restaurant membership. Reloading the page
        asks you to sign in again.
      </p>
      <Link to="/login" className="jt-pk-btn jt-pk-btn--gloss">
        Sign in
      </Link>
    </section>
  );
}

/**
 * "Account & team" content (Account.dc.html), for rendering inside the app Shell.
 * Real data only: the session's GET /auth/me result and the signed-in low-stock read.
 */
export function AccountView() {
  const { account, revision } = useSyncExternalStore(
    subscribeSession,
    getSession,
  );
  return (
    <>
      <PageHeader
        className="jt-ac-header"
        left={<h1 className="jt-ac-title">Account &amp; team</h1>}
        right={
          <>
            <NotificationBell />
            {account ? (
              <button
                type="button"
                className="jt-pk-btn jt-pk-btn--small-glass"
                aria-label="Sign out of JUTTI.AI"
                onClick={signOut}
              >
                <Icon d={SIGN_OUT} size={15} strokeWidth={1.9} />
                Sign out
              </button>
            ) : null}
          </>
        }
      />
      {/* Phones hide the desktop header (and its h1); keep the page title for screen readers. */}
      <h1 className="jt-sr-only jt-only-phone">Account &amp; team</h1>
      <PhoneHeader
        title="Account"
        actions={<NotificationBell variant="phone" />}
      />
      {account ? (
        <div className="jt-ac-layout">
          <div className="jt-ac-main">
            <Profile account={account} />
            <Team account={account} />
          </div>
          <aside className="jt-ac-aside">
            <Business account={account} />
            {account.user.role !== 'staff' &&
            import.meta.env.VITE_AUTHENTICATED_LOW_STOCK === 'true' ? (
              <StockOverview
                key={revision}
                restaurantId={account.restaurant.id}
              />
            ) : null}
            <section
              className="jt-ac-signout jt-pk-card mg"
              aria-label="Sign out"
            >
              <span>
                Signing out clears this device’s session and open chats.
              </span>
              <button
                type="button"
                className="jt-pk-btn jt-pk-btn--gloss"
                onClick={signOut}
              >
                Sign out
              </button>
            </section>
          </aside>
        </div>
      ) : (
        <SignedOut />
      )}
    </>
  );
}

/** /account and /dashboard render inside the app Shell (see App.tsx). */
export default AccountView;
