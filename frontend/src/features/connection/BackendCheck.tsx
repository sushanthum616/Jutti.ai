import { useCallback, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ThinkingDots } from '../../jutti';
import { Icon } from '../../jutti/app';
import { useResource } from '../../hooks/useResource';
import { useRestaurant } from '../../app/restaurantContext';
import { inventoryQuantity, shortDate } from '../../utils/format';
import { getBalances, getRestaurants } from './api';

const REFRESH = 'M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7';
const DB =
  'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3';
const CHEVRON = 'M9 6l6 6-6 6';
const API_BASE =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

function RefreshButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      className="jt-pk-btn jt-pk-btn--small-glass"
      onClick={onClick}
    >
      <Icon d={REFRESH} size={14} strokeWidth={2} />
      Refresh
    </button>
  );
}

/** Inline API error: the request's own message plus Try again (old ResourceState). */
function InlineError({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div role="alert" className="jt-cn-note jt-cn-note--error">
      <span className="jt-cn-note__row">
        <span className="jt-pk-pill jt-pk-pill--bad">Error</span>
        {message}
      </span>
      <button
        type="button"
        className="jt-pk-btn jt-pk-btn--small-glass"
        onClick={onRetry}
      >
        Try again
      </button>
    </div>
  );
}

function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="status" className="jt-cn-note">
      <span className="jt-cn-note__title">{title}</span>
      <span className="jt-cn-note__body">{children}</span>
    </div>
  );
}

/** Saved balances for one restaurant: GET /restaurants/{id}/inventory. */
function Balances({ id, name }: { id: number; name: string }) {
  const loader = useCallback(
    (signal: AbortSignal) => getBalances(id, signal),
    [id],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <div className="jt-cn-inner jt-cn-balances">
      <div className="jt-cn-inner__head">
        <div className="jt-cn-inner__titles">
          <h3>Saved inventory balances · {name}</h3>
          <span>Restaurant #{id} · exact quantities from the API</span>
        </div>
        <RefreshButton onClick={retry} />
      </div>
      {loading ? (
        <ThinkingDots label="Reading balances…" className="jt-cn-busy" />
      ) : null}
      {error ? <InlineError message={error} onRetry={retry} /> : null}
      {data && data.length === 0 ? (
        <Notice title="No saved inventory balances">
          This restaurant exists but has no inventory records.
        </Notice>
      ) : null}
      {data && data.length > 0 ? (
        <>
          <div
            className="jt-only-desk jt-cn-scroll"
            role="region"
            aria-label="Inventory balances"
            tabIndex={0}
          >
            <div
              role="table"
              aria-label="Saved inventory balances"
              className="jt-cn-table"
            >
              <div role="row" className="jt-cn-grid jt-cn-thead">
                <span role="columnheader">Inventory ID</span>
                <span role="columnheader">Ingredient ID</span>
                <span role="columnheader" className="jt-cn-r">
                  Quantity on hand
                </span>
                <span role="columnheader" className="jt-cn-r">
                  Updated
                </span>
              </div>
              {data.map((b) => (
                <div key={b.id} role="row" className="jt-cn-grid jt-cn-trow">
                  <span role="cell" className="jt-cn-mono">
                    #{b.id}
                  </span>
                  <span role="cell" className="jt-cn-mono">
                    #{b.ingredient_id}
                  </span>
                  <span role="cell" className="jt-cn-r jt-cn-mono jt-cn-strong">
                    {inventoryQuantity(b.quantity_on_hand)}
                  </span>
                  <span role="cell" className="jt-cn-r jt-cn-ink2">
                    {shortDate(b.updated_at)}
                  </span>
                </div>
              ))}
            </div>
          </div>
          <div
            className="jt-only-phone jt-cn-list"
            role="list"
            aria-label="Saved inventory balances"
          >
            {data.map((b) => (
              <div key={b.id} role="listitem" className="jt-cn-item">
                <span className="jt-cn-item__top">
                  <span className="jt-cn-item__name">
                    Ingredient{' '}
                    <span className="jt-cn-mono">#{b.ingredient_id}</span>
                  </span>
                  <span className="jt-cn-item__qty">
                    {inventoryQuantity(b.quantity_on_hand)} <span>on hand</span>
                  </span>
                </span>
                <span className="jt-cn-item__line">
                  <span className="jt-cn-mono">Inventory #{b.id}</span> ·
                  updated {shortDate(b.updated_at)}
                </span>
              </div>
            ))}
          </div>
        </>
      ) : null}
      <p className="jt-cn-fine">
        This check shows exact balances by ingredient ID.{' '}
        <Link to="/inventory/live">Open live inventory</Link> for names, units
        and active status. Stock risk and value are not shown here.
      </p>
    </div>
  );
}

/** GET /restaurants, then the picked restaurant's balances. */
function Restaurants() {
  const { data, loading, error, retry } = useResource(getRestaurants);
  const { restaurant, selectRestaurant } = useRestaurant();
  const selected = data?.find((r) => r.id === restaurant?.id) ?? null;
  return (
    <>
      <BackendHead>
        <RefreshButton
          onClick={() => {
            selectRestaurant(null);
            retry();
          }}
        />
      </BackendHead>
      {loading ? (
        <ThinkingDots label="Reading /restaurants…" className="jt-cn-busy" />
      ) : null}
      {error ? <InlineError message={error} onRetry={retry} /> : null}
      {data && data.length === 0 ? (
        <Notice title="No restaurants yet">
          The API answered, but it has no restaurants. Seed the database, then
          refresh.
        </Notice>
      ) : null}
      {data && data.length > 0 ? (
        <div className="jt-cn-restaurants">
          {data.map((r) => {
            const on = selected?.id === r.id;
            return (
              <button
                key={r.id}
                type="button"
                aria-pressed={on}
                className="jt-cn-rest"
                onClick={() => selectRestaurant(r)}
              >
                <span className="jt-cn-rest__icon">
                  <Icon d={DB} size={18} />
                </span>
                <span className="jt-cn-rest__text">
                  <span className="jt-cn-rest__name">{r.name}</span>
                  <span className="jt-cn-rest__meta">
                    #{r.id} · {r.currency} · {r.timezone}
                  </span>
                </span>
                <span className="jt-only-desk jt-cn-rest__cta">
                  {on ? 'Showing balances' : 'View balances →'}
                </span>
                <span
                  className="jt-only-phone jt-cn-rest__chev"
                  aria-hidden="true"
                >
                  <Icon d={CHEVRON} size={16} strokeWidth={2.2} />
                </span>
              </button>
            );
          })}
        </div>
      ) : null}
      {selected ? (
        <Balances key={selected.id} id={selected.id} name={selected.name} />
      ) : null}
    </>
  );
}

const READINESS = [
  {
    badge: 'Live from backend',
    tone: 'good',
    title: 'Restaurant and inventory reads',
    body: 'The restaurant list and per-restaurant balances use the real API contracts.',
  },
  {
    badge: 'Sample data for now',
    tone: 'warn',
    title: 'Analytics, forecasts and agents',
    body: 'Dashboard, orders, menu, forecasts and the assistant use typed sample data until their endpoints ship.',
  },
] as const;

function BackendHead({ children }: { children: ReactNode }) {
  return (
    <div className="jt-cn-backend__head">
      <div className="jt-cn-backend__titles">
        <h2 className="jt-cn-h2">Locations from your backend</h2>
        <span className="jt-cn-sub">
          Read-only check of the restaurant and inventory API{' '}
          <code className="jt-pk-chip">{API_BASE}</code>
        </span>
      </div>
      {children}
    </div>
  );
}

/**
 * Developer panel: read-only check of the restaurant + inventory API. Always calls the
 * real API (even in demo mode) and only after "Test connection" is pressed.
 */
export function BackendCheck() {
  const [tested, setTested] = useState(false);
  return (
    <section
      className="jt-panel mg jt-pk-dense jt-cn-backend"
      aria-label="Locations from your backend"
    >
      {tested ? (
        <Restaurants />
      ) : (
        <>
          <BackendHead>
            <button
              type="button"
              className="jt-pk-btn jt-pk-btn--small-black"
              onClick={() => setTested(true)}
            >
              Test connection
            </button>
          </BackendHead>
          <p className="jt-cn-hint">
            Start the API and database, allow this site in CORS, then select
            Test connection. This check always uses the real API.
          </p>
        </>
      )}
      <div className="jt-cn-ready">
        <span className="jt-cn-eyebrow">Integration readiness</span>
        {READINESS.map((r) => (
          <div key={r.title} className="jt-cn-ready__row">
            <span className="jt-cn-ready__badge">
              <span className={`jt-pk-pill jt-pk-pill--${r.tone}`}>
                {r.badge}
              </span>
            </span>
            <span className="jt-cn-ready__text">
              <span className="jt-cn-ready__title">{r.title}</span>
              <span className="jt-cn-ready__body">{r.body}</span>
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}
