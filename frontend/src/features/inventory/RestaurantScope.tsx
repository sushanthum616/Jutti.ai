import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ICONS, Icon, Pill, PillRow } from '../../jutti/app';
import { cx } from '../../jutti/components/cx';
import { EmptyCard, ErrorCard, LoadingCard } from './InventoryStates';
import { restaurantLabel, type RestaurantScope } from './useRestaurantScope';
import './inventory-common.css';

export const REFRESH_ICON =
  'M20 11a8 8 0 0 0-14.6-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.6 4.5L20 16M20 20v-4h-4';
export const EXPORT_ICON = 'M12 4v11M7 10l5 5 5-5M5 20h14';

/** Desktop header: restaurant segmented control (design `locs` / seg(on)). */
export function RestaurantSegment({ scope }: { scope: RestaurantScope }) {
  const list = scope.restaurants;
  if (!list || list.length === 0) return null;
  return (
    <div role="group" aria-label="Restaurant" className="jt-inv-seg">
      {list.map((r) => (
        <button
          key={r.id}
          type="button"
          className="jt-inv-seg__btn"
          aria-pressed={r.id === scope.selected?.id}
          onClick={() => scope.select(r)}
        >
          {restaurantLabel(r, list)}
        </button>
      ))}
    </div>
  );
}

/** Phone: restaurant pills row (design `jtLocs`) plus a trailing chip. */
export function RestaurantPills({
  scope,
  trailing,
}: {
  scope: RestaurantScope;
  trailing?: ReactNode;
}) {
  const list = scope.restaurants ?? [];
  return (
    <PillRow label="Restaurant">
      {list.map((r) => (
        <Pill
          key={r.id}
          pressed={r.id === scope.selected?.id}
          onClick={() => scope.select(r)}
        >
          {restaurantLabel(r, list)}
        </Pill>
      ))}
      {trailing}
    </PillRow>
  );
}

/** Header sync chip: dot (grey loading / green ready / red error) + text. */
export function SyncState({
  state,
  children,
}: {
  state: 'loading' | 'ready' | 'error';
  children: ReactNode;
}) {
  return (
    <span className="jt-inv-sync">
      <span
        aria-hidden="true"
        className={cx(
          'jt-inv-sync__dot',
          state === 'ready' && 'jt-inv-sync__dot--good',
          state === 'error' && 'jt-inv-sync__dot--bad',
        )}
      />
      {children}
    </span>
  );
}

export function ReadOnlyBadge() {
  return <span className="jt-inv-readonly">Read-only</span>;
}

export function RefreshRound({
  label,
  onClick,
  disabled = false,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className="jt-inv-round"
      aria-label={label}
      aria-disabled={disabled}
      onClick={disabled ? undefined : onClick}
    >
      <Icon d={REFRESH_ICON} size={16} strokeWidth={2} />
    </button>
  );
}

/**
 * Everything the page shows before a restaurant is usable: list loading, list error,
 * no restaurants, a removed remembered restaurant, or nothing chosen yet.
 * Returns null once a restaurant is selected.
 */
export function RestaurantGate({
  scope,
  emptyCopy,
  chooseCopy,
}: {
  scope: RestaurantScope;
  emptyCopy: string;
  chooseCopy: string;
}) {
  if (scope.loading) return <LoadingCard message="Reading your restaurants…" />;
  if (scope.error)
    return (
      <ErrorCard
        chip="Couldn't load restaurants"
        title="We couldn’t load this view"
        message={scope.error}
        retry={scope.retry}
        extra={
          <Link to="/connection" className="jt-inv-btn jt-inv-btn--glass">
            Check connections
          </Link>
        }
      />
    );
  const list = scope.restaurants;
  if (!list) return null;
  if (list.length === 0)
    return (
      <EmptyCard
        icon={ICONS.home}
        title="No restaurants yet"
        label="No restaurants"
        actions={
          <Link to="/connection" className="jt-inv-btn jt-inv-btn--gloss">
            Open connections
          </Link>
        }
      >
        {emptyCopy}
      </EmptyCard>
    );
  if (scope.selected) return null;
  return (
    <EmptyCard
      icon={ICONS.box}
      title={
        scope.stale ? 'Restaurant no longer listed' : 'Choose a restaurant'
      }
      label="Choose a restaurant"
      actions={
        <div
          role="group"
          aria-label="Choose a restaurant"
          className="jt-inv-state__actions"
        >
          {list.map((r) => (
            <button
              key={r.id}
              type="button"
              className="jt-inv-btn jt-inv-btn--glass"
              onClick={() => scope.select(r)}
            >
              {restaurantLabel(r, list)}
            </button>
          ))}
        </div>
      }
    >
      {scope.stale
        ? 'The previous restaurant is no longer in the returned list. Choose another restaurant.'
        : chooseCopy}
    </EmptyCard>
  );
}
