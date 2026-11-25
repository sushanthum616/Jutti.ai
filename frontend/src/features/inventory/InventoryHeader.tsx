import type { ReactNode } from 'react';
import {
  Icon,
  NotificationBell,
  PageHeader,
  PhoneHeader,
  PhoneHeaderButton,
  PillRow,
  useIsPhone,
} from '../../jutti/app';
import {
  EXPORT_ICON,
  REFRESH_ICON,
  ReadOnlyBadge,
  RefreshRound,
  RestaurantPills,
  RestaurantSegment,
  SyncState,
} from './RestaurantScope';
import type { RestaurantScope } from './useRestaurantScope';

/**
 * Header shared by the Inventory family. Desktop: frosted bar (restaurants, sync chip,
 * Read-only, refresh, bell, primary action). Phone: title bar + pill row. Only one of the
 * two is rendered so each control exists once for assistive tech.
 */
export function InventoryHeader({
  title,
  scope,
  extraLeft,
  phoneExtra,
  sync,
  syncState,
  refreshLabel,
  onRefresh,
  refreshDisabled = false,
  onExport,
  exportDisabled = true,
  rightAction,
  phoneTrailing,
}: {
  title: string;
  scope?: RestaurantScope;
  /** Desktop: after the restaurant control (e.g. the date picker). */
  extraLeft?: ReactNode;
  /** Phone: under the pill row (e.g. the full-width date trigger). */
  phoneExtra?: ReactNode;
  sync: ReactNode;
  syncState: 'loading' | 'ready' | 'error';
  refreshLabel: string;
  onRefresh: () => void;
  refreshDisabled?: boolean;
  /** Export CSV (desktop gloss button + phone round button). */
  onExport?: () => void;
  exportDisabled?: boolean;
  /** Desktop replacement for Export (e.g. "Saved inventory" link). */
  rightAction?: ReactNode;
  /** Phone: last chip in the restaurant row (defaults to the refresh pill when exporting). */
  phoneTrailing?: ReactNode;
}) {
  const phone = useIsPhone();
  if (phone) {
    return (
      <>
        <PhoneHeader
          title={title}
          actions={
            <>
              {onExport ? (
                <PhoneHeaderButton
                  label="Export CSV"
                  aria-disabled={exportDisabled}
                  className={exportDisabled ? 'jt-inv-round-off' : undefined}
                  onClick={exportDisabled ? undefined : onExport}
                >
                  <Icon d={EXPORT_ICON} size={17} strokeWidth={2} />
                </PhoneHeaderButton>
              ) : (
                <PhoneHeaderButton label={refreshLabel} onClick={onRefresh}>
                  <Icon d={REFRESH_ICON} size={16} strokeWidth={2} />
                </PhoneHeaderButton>
              )}
              <NotificationBell variant="phone" />
            </>
          }
        />
        {scope ? (
          <RestaurantPills
            scope={scope}
            trailing={
              phoneTrailing ??
              (onExport ? (
                <RefreshPill
                  label={refreshLabel}
                  onClick={onRefresh}
                  state={syncState}
                />
              ) : undefined)
            }
          />
        ) : onExport ? (
          <PillRow label="Data">
            <RefreshPill
              label={refreshLabel}
              onClick={onRefresh}
              state={syncState}
            />
          </PillRow>
        ) : null}
        {phoneExtra}
      </>
    );
  }
  return (
    <PageHeader
      left={
        <>
          {scope ? <RestaurantSegment scope={scope} /> : null}
          {extraLeft}
          <SyncState state={syncState}>{sync}</SyncState>
          <ReadOnlyBadge />
        </>
      }
      right={
        <>
          <RefreshRound
            label={refreshLabel}
            onClick={onRefresh}
            disabled={refreshDisabled}
          />
          <NotificationBell />
          {rightAction}
          {onExport ? (
            <button
              type="button"
              className="jt-inv-export"
              aria-disabled={exportDisabled}
              onClick={exportDisabled ? undefined : onExport}
            >
              <Icon d={EXPORT_ICON} size={15} strokeWidth={2} />
              Export CSV
            </button>
          ) : null}
        </>
      }
    />
  );
}

/** Phone pill: state dot + "Refresh" + icon (design `jtChipOff`). */
function RefreshPill({
  label,
  onClick,
  state,
}: {
  label: string;
  onClick: () => void;
  state: 'loading' | 'ready' | 'error';
}) {
  return (
    <button
      type="button"
      className="jt-pill"
      aria-label={label}
      onClick={onClick}
    >
      <span
        aria-hidden="true"
        className={`jt-inv-sync__dot${state === 'ready' ? ' jt-inv-sync__dot--good' : state === 'error' ? ' jt-inv-sync__dot--bad' : ''}`}
      />
      Refresh
      <Icon d={REFRESH_ICON} size={14} strokeWidth={2} />
    </button>
  );
}
