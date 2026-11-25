import { Link } from 'react-router-dom';
import { BriefingSlab, KpiTile, SlabHighlight } from '../../jutti/app';
import { n, type InvRow } from './inventoryRows';

/** Glossy slab: demo = items needing a look (sample thresholds); live = balance coverage. */
export function InventorySummary({
  rows,
  live,
  restaurantName,
  attention,
  toggleAttention,
}: {
  rows: InvRow[];
  live: boolean;
  restaurantName: string;
  attention: boolean;
  toggleAttention: () => void;
}) {
  if (live) {
    const tracked = rows.filter((r) => !r.missing).length;
    const missing = rows.filter((r) => !r.missing && r.qty === null).length;
    return (
      <BriefingSlab
        className="jt-inv-slab"
        ariaLabel="Stock summary"
        eyebrow={`Inventory · ${restaurantName}`}
        title={
          <>
            {tracked} {tracked === 1 ? 'ingredient' : 'ingredients'} on record,{' '}
            <SlabHighlight>
              {missing === 0
                ? 'every one with a saved balance.'
                : `${missing} without a saved balance.`}
            </SlabHighlight>
          </>
        }
        body="Saved quantities in their recorded units, read straight from your backend. These reads don’t include low-stock thresholds, usage, waste, forecasts or stock value."
        actions={
          <>
            <Link to="/inventory/consumption" className="jt-inv-slab-white">
              Estimate usage
            </Link>
            <Link to="/inventory/shortages" className="jt-frost-btn">
              Check a menu plan
            </Link>
          </>
        }
      />
    );
  }
  const low = rows.filter((r) => r.demo?.low);
  const worst = low.find((r) => r.demo?.critical) ?? low[0];
  const body = worst
    ? `${worst.name} is at ${worst.qty} ${worst.unit} against a ${n(worst.demo!.minimum)} ${worst.unit} minimum. ${low.length - 1} more items are under their minimum.`
    : 'Everything is at or above its minimum.';
  return (
    <BriefingSlab
      className="jt-inv-slab"
      ariaLabel="Stock summary"
      eyebrow="Inventory · Sample data"
      title={
        <>
          {low.length} items need a look{' '}
          <SlabHighlight>before the weekend.</SlabHighlight>
        </>
      }
      body={body}
      actions={
        <>
          <button
            type="button"
            className="jt-inv-slab-white"
            onClick={toggleAttention}
          >
            {attention ? 'Show all items' : 'Show items that need attention'}
          </button>
          <Link to="/forecast" className="jt-frost-btn">
            See forecast
          </Link>
        </>
      }
    />
  );
}

/** KPI tiles. Live tiles only count what the two reads return. */
export function InventoryKpis({
  rows,
  live,
}: {
  rows: InvRow[];
  live: boolean;
}) {
  const delay = (i: number) => 0.35 + i * 0.06;
  if (live) {
    const tracked = rows.filter((r) => !r.missing);
    const orphans = rows.length - tracked.length;
    const withBalance = tracked.filter((r) => r.qty !== null).length;
    const missing = tracked.length - withBalance;
    const inactive = tracked.filter(
      (r) => r.status.label === 'Inactive',
    ).length;
    return (
      <>
        <KpiTile
          label="Tracked ingredients"
          source="Inventory"
          value={tracked.length}
          delta={
            orphans
              ? `${orphans} balance${orphans === 1 ? '' : 's'} unmatched`
              : 'all balances matched'
          }
          tone={orphans ? 'warn' : 'good'}
          delay={delay(0)}
        />
        <KpiTile
          label="Balances saved"
          source="Counts"
          value={withBalance}
          delta="exact quantities"
          tone="info"
          delay={delay(1)}
        />
        <KpiTile
          label="No saved balance"
          source="Counts"
          value={missing}
          delta="not zero stock"
          tone={missing ? 'warn' : 'good'}
          delay={delay(2)}
        />
        <KpiTile
          label="Inactive"
          source="Inventory"
          value={inactive}
          delta="still listed"
          tone="info"
          delay={delay(3)}
        />
      </>
    );
  }
  const low = rows.filter((r) => r.demo?.low);
  const critical = low.filter((r) => r.demo?.critical).length;
  return (
    <>
      <KpiTile
        label="Tracked ingredients"
        source="Inventory"
        value={rows.length}
        delta="sample snapshot"
        tone="info"
        delay={delay(0)}
      />
      <KpiTile
        label="Need attention"
        source="Counts"
        value={low.length}
        delta={`${critical} critical`}
        tone={critical ? 'bad' : 'good'}
        delay={delay(1)}
      />
      <KpiTile
        label="Healthy"
        source="Counts"
        value={rows.length - low.length}
        delta="at or above minimum"
        tone="good"
        delay={delay(2)}
      />
      <KpiTile
        label="Projected short"
        source="POS"
        value={rows.filter((r) => (r.demo?.shortage ?? 0) > 0).length}
        delta="vs projected need"
        tone="warn"
        delay={delay(3)}
      />
    </>
  );
}
