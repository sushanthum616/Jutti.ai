import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../jutti';
import {
  Icon,
  KpiTile,
  NotificationBell,
  PageHeader,
  PhoneHeader,
  PhoneHeaderButton,
  Pill,
  PillRow,
  useIsPhone,
} from '../../jutti/app';
import {
  AskField,
  DotChip,
  LoadingCard,
  LocSeg,
  MessageCard,
  PAGE_ICONS,
  RoundButton,
  type LocOption,
  type Tone,
} from './pageParts';
import { OrdersTable } from './OrdersTable';
import { ChannelAside, type TipState } from './ChannelAside';
import {
  EMPTY_FILTERS,
  filterOrders,
  orderKpis,
  spanText,
  type OrderFilters,
  type OrderRow,
} from './orderModel';
import './orders.css';

export type OrdersBody =
  | { kind: 'loading'; label: string }
  | {
      kind: 'message';
      tone: 'empty' | 'error';
      title: string;
      body: ReactNode;
      actions?: ReactNode;
    }
  | { kind: 'ready'; rows: OrderRow[] };

export interface RestaurantPicker {
  options: ReadonlyArray<LocOption<number>>;
  value: number | null;
  onPick: (id: number) => void;
  onRefresh: () => void;
  refreshing: boolean;
}

export interface OrdersViewProps {
  restaurantName: string | null;
  timezone: string;
  currency: string;
  /** Live only: restaurant segmented control / phone pills + refresh. */
  picker?: RestaurantPicker;
  chips: ReadonlyArray<{ tone: Tone; label: string }>;
  /** e.g. "Restaurant removed" banner. */
  banner?: ReactNode;
  body: OrdersBody;
  /** Refresh the orders list (hidden when there is nothing to refresh). */
  onRefresh?: () => void;
  refreshing?: boolean;
  /** Receives the currently filtered rows (export what the manager sees). */
  onExport?: (rows: OrderRow[]) => void;
  onOpen: (row: OrderRow) => void;
  detail?: ReactNode;
}

function Kpis({ rows, timezone }: { rows: OrderRow[]; timezone: string }) {
  return (
    <section aria-label="Order totals" className="jt-or-kpis">
      {orderKpis(rows, spanText(rows, timezone)).map((k, i) => (
        <KpiTile
          key={k.label}
          label={k.label}
          value={k.value}
          source="POS"
          note={k.hint}
          delay={0.3 + i * 0.06}
        />
      ))}
    </section>
  );
}

function Headers({
  picker,
  chips,
  onExport,
}: Pick<OrdersViewProps, 'picker' | 'chips'> & { onExport?: () => void }) {
  const phone = useIsPhone();
  const exportIcon = <Icon d={PAGE_ICONS.down} size={15} strokeWidth={2} />;
  return (
    <>
      <PageHeader
        left={
          <>
            {picker && !phone && picker.options.length > 0 ? (
              <LocSeg
                label="Restaurant"
                options={picker.options}
                value={picker.value}
                onPick={picker.onPick}
              />
            ) : null}
            {chips.map((c) => (
              <DotChip key={c.label} tone={c.tone}>
                {c.label}
              </DotChip>
            ))}
          </>
        }
        right={
          <>
            <AskField />
            <NotificationBell />
            {picker ? (
              <RoundButton
                label="Refresh restaurants"
                icon={PAGE_ICONS.refresh}
                onClick={picker.onRefresh}
                disabled={picker.refreshing}
              />
            ) : null}
            <Button
              className="jt-or-primary"
              icon={exportIcon}
              disabled={!onExport}
              onClick={onExport}
            >
              Export orders
            </Button>
          </>
        }
      />
      <PhoneHeader
        title="Orders"
        actions={
          <>
            <PhoneHeaderButton
              label="Export orders as CSV"
              disabled={!onExport}
              onClick={onExport}
            >
              <Icon d={PAGE_ICONS.down} size={18} strokeWidth={1.9} />
            </PhoneHeaderButton>
            <NotificationBell variant="phone" />
          </>
        }
      />
      {phone ? (
        // Remount when restaurants arrive so scroll-snap starts at the first pill.
        <PillRow key={picker?.options.length ?? 0} label="Restaurant">
          {picker?.options.map((o) => (
            <Pill
              key={o.id}
              aria-label={`Restaurant: ${o.label}`}
              pressed={o.id === picker.value}
              onClick={() => picker.onPick(o.id)}
            >
              {o.label}
            </Pill>
          ))}
          {chips.map((c) => (
            <DotChip key={c.label} tone={c.tone} phone>
              {c.label}
            </DotChip>
          ))}
        </PillRow>
      ) : null}
    </>
  );
}

/** The Orders page (Orders.dc.html) for both sources: demo fixtures and saved backend orders. */
export function OrdersView(props: OrdersViewProps) {
  const {
    restaurantName,
    timezone,
    body,
    onRefresh,
    refreshing,
    onOpen,
    detail,
  } = props;
  const [tipState, setTipState] = useState<TipState>('open');
  const [filters, setFilters] = useState<OrderFilters>(EMPTY_FILTERS);
  const [page, setPage] = useState(0);
  const rows = body.kind === 'ready' ? body.rows : null;
  const filtered = rows ? filterOrders(rows, filters) : [];
  const onExport =
    props.onExport && rows ? () => props.onExport?.(filtered) : undefined;
  const withChannels =
    !!rows &&
    rows.length > 0 &&
    rows.every((r) => r.channel && r.total !== null);
  return (
    <>
      <Headers picker={props.picker} chips={props.chips} onExport={onExport} />
      {props.banner}
      <div className="jt-or-wrap">
        {/* A div, not <main>: the app shell already provides the page's one main landmark. */}
        <div className="jt-or-main">
          <section className="jt-or-intro mg" aria-labelledby="or-title">
            <div className="jt-or-intro__text">
              <span className="jt-or-eyebrow">
                Saved sales{restaurantName ? ` · ${restaurantName}` : ''}
              </span>
              <h1 id="or-title" className="jt-or-h1">
                Orders
              </h1>
              <p className="jt-or-lede">
                Every saved order from your POS, with item prices as they were
                at the time of sale.
              </p>
            </div>
            {onRefresh ? (
              <Button
                variant="glass"
                icon={<Icon d={PAGE_ICONS.refresh} size={15} strokeWidth={2} />}
                onClick={onRefresh}
                disabled={refreshing}
              >
                Refresh orders
              </Button>
            ) : null}
          </section>

          {body.kind === 'loading' ? <LoadingCard label={body.label} /> : null}
          {body.kind === 'message' ? (
            <MessageCard
              kind={body.tone}
              title={body.title}
              actions={body.actions}
            >
              {body.body}
            </MessageCard>
          ) : null}
          {rows ? (
            <>
              <Kpis rows={rows} timezone={timezone} />
              <OrdersTable
                rows={rows}
                filtered={filtered}
                filters={filters}
                setFilters={setFilters}
                page={page}
                setPage={setPage}
                restaurantName={restaurantName ?? ''}
                timezone={timezone}
                onOpen={onOpen}
              />
            </>
          ) : null}

          <p className="jt-or-foot">
            Completing or cancelling orders happens in your POS, not here.{' '}
            <Link to="/dashboard/live">See recorded sales totals</Link>
          </p>
        </div>
        {rows && withChannels ? (
          <ChannelAside rows={rows} tipState={tipState} onTip={setTipState} />
        ) : null}
      </div>
      {detail}
    </>
  );
}
