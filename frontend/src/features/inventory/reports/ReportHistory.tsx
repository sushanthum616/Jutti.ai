import { Link } from 'react-router-dom';
import { Button } from '../../../jutti';
import { Icon } from '../../../jutti/app';
import { exportCsv } from '../../../utils/format';
import { PAGE_ICONS, RelayDots, RoundButton } from '../../orders/pageParts';
import {
  KIND_META,
  signedQuantity,
  when,
  type History,
  type ReportRestaurant,
} from './reportModel';

export interface HistoryState {
  data: History | null;
  loading: boolean;
  error: string | null;
  retry: () => void;
  page: number;
  newer: () => void;
  older: () => void;
  refresh: () => void;
}

/** Sign-in prompt shown instead of movement history in checkpoint mode. */
export function HistoryGate() {
  return (
    <div role="status" className="jt-rp-gate">
      <span className="jt-rp-gate__icon">
        <Icon d={PAGE_ICONS.lock} size={15} strokeWidth={2} color="#8A4A0B" />
      </span>
      <span className="jt-rp-gate__text">
        Movement history needs a signed-in owner or manager of this restaurant.
        <Link to="/login" className="jt-pbtn jt-pbtn--primary jt-rp-self-start">
          Sign in
        </Link>
      </span>
    </div>
  );
}

/** "Movement history" tab: newest first, 50 per page, cursor pagination. */
export function ReportHistory({
  restaurant,
  ingredientId,
  state,
}: {
  restaurant: ReportRestaurant;
  ingredientId: number;
  state: HistoryState;
}) {
  const { data, loading, error, retry, page } = state;
  const exportPage = () =>
    data &&
    exportCsv(
      `jutti-movements-${ingredientId}-page-${page}.csv`,
      [
        'Movement',
        'Kind',
        'Quantity change',
        'Unit',
        'Recorded',
        'Reason',
        'Operation',
        'Order',
        'Reverses',
      ],
      data.movements.map((m) => [
        m.movement_id,
        m.kind,
        m.quantity_delta,
        m.unit,
        m.operation_recorded_at,
        m.reason,
        m.operation_id,
        m.order_id ?? '',
        m.reverses_operation_id ?? '',
      ]),
    );
  return (
    <>
      <div className="jt-rp-histhead">
        <span className="jt-rp-sub">
          Recorded times · {restaurant.timezone}
        </span>
        <span className="jt-rp-histhead__btns">
          <RoundButton
            label="Export this page as CSV"
            icon={PAGE_ICONS.down}
            onClick={exportPage}
            disabled={!data}
          />
          <RoundButton
            label="Refresh history"
            icon={PAGE_ICONS.refresh}
            onClick={state.refresh}
            disabled={loading}
          />
        </span>
      </div>
      {loading ? (
        <div
          role="status"
          aria-label="Loading movements…"
          className="jt-rp-busy"
        >
          <RelayDots />
          Loading movements…
        </div>
      ) : null}
      {error ? (
        <div role="alert" className="jt-rp-inline-alert">
          <span>{error}</span>
          <Button variant="glass" onClick={retry}>
            Try again
          </Button>
        </div>
      ) : null}
      {data && data.movements.length === 0 ? (
        <p className="jt-rp-idle">No movement entries on this page.</p>
      ) : null}
      {data && data.movements.length > 0 ? (
        <ol aria-label="Inventory movements" className="jt-rp-moves">
          {data.movements.map((m, i) => {
            const meta = KIND_META[m.kind];
            const refs = [`#${m.movement_id}`, `Op #${m.operation_id}`];
            if (m.order_id !== null) refs.push(`Order #${m.order_id}`);
            if (m.reverses_operation_id !== null)
              refs.push(`Reverses #${m.reverses_operation_id}`);
            const negative = m.quantity_delta.startsWith('-');
            return (
              <li
                key={m.movement_id}
                className="jt-rp-move"
                style={{ animationDelay: `${0.05 + i * 0.05}s` }}
              >
                <span className={`jt-rp-move__icon jt-rp-bg--${meta.tone}`}>
                  <Icon d={meta.icon} size={14} strokeWidth={2.2} />
                </span>
                <span className="jt-rp-move__body">
                  <span className="jt-rp-move__top">
                    <span className="jt-rp-move__kind">{meta.label}</span>
                    <span
                      className={
                        negative
                          ? 'jt-rp-move__delta is-neg'
                          : 'jt-rp-move__delta'
                      }
                    >
                      {signedQuantity(m.quantity_delta, m.unit)}
                    </span>
                  </span>
                  <span className="jt-rp-move__reason">{m.reason}</span>
                  <span className="jt-rp-move__when">
                    <time dateTime={m.operation_recorded_at}>
                      {when(
                        m.operation_recorded_at,
                        restaurant.timezone,
                        'short',
                      )}
                    </time>
                  </span>
                  <span className="jt-rp-move__refs">{refs.join(' · ')}</span>
                </span>
              </li>
            );
          })}
        </ol>
      ) : null}
      <div className="jt-rp-pager">
        <Button
          variant="glass"
          aria-label="Newer movements"
          disabled={loading || page === 1}
          onClick={state.newer}
        >
          Newer
        </Button>
        <span className="jt-rp-sub">
          Page {page}
          {data ? ` · ${data.reconciliation.movement_count} movements` : ''}
        </span>
        <Button
          variant="glass"
          aria-label="Older movements"
          disabled={loading || !data?.next_before_movement_id}
          onClick={state.older}
        >
          Older
        </Button>
      </div>
      <p className="jt-rp-note">
        Each page is a fresh snapshot, not a frozen export. Recorded times don’t
        prove when stock physically changed. This view doesn’t fix
        discrepancies.
      </p>
    </>
  );
}
