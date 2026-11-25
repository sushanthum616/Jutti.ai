import { useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getInventory } from './api';
import { useResource } from '../../hooks/useResource';
import { InventoryScreen } from './InventoryScreen';
import { demoRows } from './inventoryRows';

/** /inventory: the shared Inventory view on the sample fixtures (api.ts). */
export default function InventoryPage() {
  const { data, loading, error, retry } = useResource(getInventory);
  const [params, setParams] = useSearchParams();
  const attention = params.get('status') === 'attention';
  const rows = useMemo(() => (data ? demoRows(data) : null), [data]);
  return (
    <InventoryScreen
      source="demo"
      restaurantName="Sample restaurant"
      sync="Sample snapshot · illustrative stock risks"
      rows={rows}
      loading={loading}
      error={error}
      retry={retry}
      onRefresh={retry}
      attention={attention}
      setAttention={(on) =>
        setParams((p) => {
          if (on) p.set('status', 'attention');
          else p.delete('status');
          return p;
        })
      }
      footnote={
        <>
          Sample data: stock risks, usage and suggestions here are illustrative.{' '}
          <Link to="/inventory/live">Open live inventory</Link> for saved
          balances, or{' '}
          <Link to="/inventory/consumption">
            estimate usage from completed orders
          </Link>
          .
        </>
      }
    />
  );
}
