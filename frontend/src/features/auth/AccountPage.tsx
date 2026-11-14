import { useCallback, useSyncExternalStore } from 'react';
import { Link } from 'react-router-dom';
import { getSession, subscribeSession, signOut } from './session';
import { getSignedInLowStock } from '../inventory/reportApi';
import { useResource } from '../../hooks/useResource';
import { ResourceState } from '../../components/UI';
import './login.css';

function StockOverview({ restaurantId }: { restaurantId: number }) {
  const load = useCallback(
    (signal: AbortSignal) => getSignedInLowStock(restaurantId, signal),
    [restaurantId],
  );
  const { data, loading, error, retry } = useResource(load);
  return (
    <section className="account-panel">
      <h2>Inventory overview</h2>
      {data ? (
        data.ingredients.length ? (
          <dl className="account-metrics">
            <div>
              <dt>Recorded ingredients</dt>
              <dd>{data.ingredients.length}</dd>
            </div>
            <div>
              <dt>At or below threshold</dt>
              <dd>
                {
                  data.ingredients.filter((row) => row.status === 'low_stock')
                    .length
                }
              </dd>
            </div>
            <div>
              <dt>Unknown stock</dt>
              <dd>
                {
                  data.ingredients.filter(
                    (row) => row.status === 'unknown_stock',
                  ).length
                }
              </dd>
            </div>
          </dl>
        ) : (
          <p>No ingredients are recorded for this restaurant.</p>
        )
      ) : (
        <ResourceState loading={loading} error={error} retry={retry} />
      )}
      <Link className="button" to="/inventory/reports">
        Open inventory reports
      </Link>
    </section>
  );
}

export default function AccountPage() {
  const { account, revision } = useSyncExternalStore(
    subscribeSession,
    getSession,
  );
  return (
    <main className="account-dashboard">
      {account ? (
        <>
          <header className="account-dashboard-header">
            <div>
              <p>Restaurant dashboard</p>
              <h1>{account.restaurant.name}</h1>
              <p>
                Signed in as <strong>{account.user.name}</strong> ·{' '}
                {account.user.role}
              </p>
            </div>
            <button className="button" onClick={signOut}>
              Sign out
            </button>
          </header>
          {account.user.role !== 'staff' &&
            import.meta.env.VITE_AUTHENTICATED_LOW_STOCK === 'true' && (
              <StockOverview
                key={revision}
                restaurantId={account.restaurant.id}
              />
            )}
          <section className="account-panel">
            <h2>Restaurant details</h2>
            <dl className="account-metrics">
              <div>
                <dt>Restaurant ID</dt>
                <dd>{account.restaurant.id}</dd>
              </div>
              <div>
                <dt>Currency</dt>
                <dd>{account.restaurant.currency}</dd>
              </div>
              <div>
                <dt>Time zone</dt>
                <dd>{account.restaurant.timezone}</dd>
              </div>
            </dl>
          </section>
        </>
      ) : (
        <section className="account-panel">
          <h1>Your restaurant dashboard</h1>
          <p>
            Please sign in to verify your restaurant membership. A page reload
            requires a fresh sign-in.
          </p>
          <Link className="button primary" to="/login">
            Sign in
          </Link>
        </section>
      )}
    </main>
  );
}
