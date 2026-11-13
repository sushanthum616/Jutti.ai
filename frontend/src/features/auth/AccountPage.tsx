import { useSyncExternalStore } from 'react';
import { Link } from 'react-router-dom';
import { getSession, subscribeSession, signOut } from './session';
export default function AccountPage() {
  const { account } = useSyncExternalStore(subscribeSession, getSession);
  return (
    <main className="public-container" style={{ paddingBlock: 64 }}>
      <h1>Your restaurant account</h1>
      {account ? (
        <>
          <p>
            Signed in as <strong>{account.user.name}</strong> ·{' '}
            {account.user.role}
          </p>
          <h2>{account.restaurant.name}</h2>
          <p>
            Restaurant #{account.restaurant.id} · {account.restaurant.currency}{' '}
            · {account.restaurant.timezone}
          </p>
          <p>
            Membership verified by the backend. Other operational pages still
            have separate authorization boundaries.
          </p>
          {import.meta.env.VITE_AUTHENTICATED_LOW_STOCK === 'true' &&
            account.user.role !== 'staff' && (
              <p>
                <Link to="/inventory/reports">Open inventory reports</Link>
              </p>
            )}
          <button className="button" onClick={signOut}>
            Sign out
          </button>
        </>
      ) : (
        <>
          <p>
            Please sign in to verify your restaurant membership. Sessions are
            not retained after a reload.
          </p>
          <Link className="button" to="/login">
            Sign in
          </Link>
        </>
      )}
      <p>
        <Link to="/dashboard/live">Open live dashboard</Link>
      </p>
    </main>
  );
}
