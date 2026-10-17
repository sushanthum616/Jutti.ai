import { useCallback, useState } from 'react';
import { Database, Plug, RefreshCw } from 'lucide-react';
import { getRestaurants, getBalances } from './api';
import { useResource } from '../../hooks/useResource';
import { Badge, PageHeading, Panel, ResourceState } from '../../components/UI';
import { inventoryQuantity, shortDate } from '../../utils/format';
import { Link } from 'react-router-dom';
import { useRestaurant } from '../../app/restaurantContext';
function Balances({ id }: { id: number }) {
  const loader = useCallback(
    (signal: AbortSignal) => getBalances(id, signal),
    [id],
  );
  const { data, loading, error, retry } = useResource(loader);
  return (
    <Panel
      title="Saved inventory balances"
      subtitle={`Restaurant #${id} · exact quantities returned by the current API`}
      action={
        <button className="button small" onClick={retry}>
          <RefreshCw size={14} />
          Refresh
        </button>
      }
    >
      <ResourceState
        {...{ loading, error, retry }}
        empty={data?.length === 0}
        emptyTitle="No saved inventory balances"
        emptyDescription="This restaurant exists but has no inventory records."
      />
      {data && data.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Inventory ID</th>
                <th>Ingredient ID</th>
                <th>Quantity on hand</th>
                <th>Updated</th>
              </tr>
            </thead>
            <tbody>
              {data.map((b) => (
                <tr key={b.id}>
                  <td>#{b.id}</td>
                  <td>#{b.ingredient_id}</td>
                  <td className="text-strong">
                    {inventoryQuantity(b.quantity_on_hand)}
                  </td>
                  <td>{shortDate(b.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="connection-note">
        This connection check shows exact balances by ingredient ID.{' '}
        <Link className="text-link" to="/inventory/live">
          Open live inventory
        </Link>{' '}
        for names, units and active status. Stock risk and value are not
        available here.
      </p>
    </Panel>
  );
}
function ConnectedRestaurants() {
  const { data, loading, error, retry } = useResource(getRestaurants);
  const { restaurant, selectRestaurant } = useRestaurant();
  const selected = data?.find((r) => r.id === restaurant?.id) ?? null;
  return (
    <>
      <Panel
        title="Restaurants from your backend"
        subtitle="Read-only integration with the existing FastAPI contract"
        action={
          <button
            className="button small"
            onClick={() => {
              selectRestaurant(null);
              retry();
            }}
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        }
      >
        <ResourceState
          {...{ loading, error, retry }}
          empty={data?.length === 0}
          emptyTitle="No restaurants yet"
          emptyDescription="The API is connected. Ask your backend teammate to seed the intended local database."
        />
        {data && data.length > 0 && (
          <div className="restaurant-list">
            {data.map((r) => (
              <button
                key={r.id}
                className={selected?.id === r.id ? 'selected' : ''}
                onClick={() => selectRestaurant(r)}
              >
                <span className="restaurant-icon">
                  <Database size={20} />
                </span>
                <div>
                  <strong>{r.name}</strong>
                  <small>
                    #{r.id} · {r.currency} · {r.timezone}
                  </small>
                </div>
                <span>View balances →</span>
              </button>
            ))}
          </div>
        )}
      </Panel>
      {selected && <Balances key={selected.id} id={selected.id} />}
    </>
  );
}
export default function ConnectionPage() {
  const [connect, setConnect] = useState(false);
  return (
    <>
      <PageHeading
        eyebrow="BUILT TO WORK TOGETHER"
        title="Connect the work behind the scenes."
        description="Verify your team’s existing restaurant and inventory APIs, without changing data."
        action={<Badge tone="neutral">Read-only connection</Badge>}
      />
      <div className="connection-intro">
        <span className="connection-symbol">
          <Plug size={30} />
        </span>
        <div>
          <h2>Your frontend, meet your backend.</h2>
          <p>
            This screen always uses the actual API, even when the rest of the
            workspace is in demo mode.
          </p>
          <code>
            {import.meta.env.VITE_API_BASE_URL ||
              'http://localhost:8000/api/v1'}
          </code>
        </div>
        {!connect && (
          <button className="button primary" onClick={() => setConnect(true)}>
            Test connection
          </button>
        )}
      </div>
      {connect ? (
        <ConnectedRestaurants />
      ) : (
        <div className="info-box">
          Start FastAPI and PostgreSQL using your team’s setup instructions,
          allow this frontend’s origin in CORS, then select Test connection.
        </div>
      )}
      <Panel
        title="Integration readiness"
        subtitle="Based on the repository you shared"
      >
        <div className="integration-grid">
          <div>
            <Badge tone="success">Implemented in backend</Badge>
            <h3>Restaurant & inventory reads</h3>
            <p>
              Restaurant list and per-restaurant inventory balances use the
              exact existing response contracts.
            </p>
          </div>
          <div>
            <Badge tone="warning">Backend handoff needed</Badge>
            <h3>Analytics, forecasting & agents</h3>
            <p>
              The dashboard, order list, menu analytics, forecast, and assistant
              use typed demo fixtures. Proposed contracts are documented for
              your teammates.
            </p>
          </div>
        </div>
      </Panel>
    </>
  );
}
