import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../../jutti';
import {
  Icon,
  NotificationBell,
  PageHeader,
  PhoneHeader,
  PhoneHeaderButton,
  Pill,
  PillRow,
  useIsPhone,
} from '../../../jutti/app';
import {
  AskField,
  DotChip,
  LocSeg,
  MessageCard,
  PAGE_ICONS,
  RoundButton,
  type LocOption,
  type Tone,
} from '../../orders/pageParts';

export interface ReportChip {
  tone: Tone;
  label: string;
}
export interface ReportPicker {
  options: ReadonlyArray<LocOption<number>>;
  value: number | null;
  onPick: (id: number) => void;
  onRefresh: () => void;
  refreshing: boolean;
}

/** Desktop header + phone header/pill row for every Reports state. */
export function ReportFrame({
  chips,
  picker,
  onExport,
  children,
}: {
  chips: ReadonlyArray<ReportChip>;
  picker?: ReportPicker;
  onExport: (() => void) | null;
  children: ReactNode;
}) {
  const phone = useIsPhone();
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
              className="jt-rp-primary"
              icon={<Icon d={PAGE_ICONS.down} size={15} strokeWidth={2} />}
              disabled={!onExport}
              onClick={onExport ?? undefined}
            >
              Export CSV
            </Button>
          </>
        }
      />
      <PhoneHeader
        title="Reports"
        actions={
          <>
            <PhoneHeaderButton
              label="Export stock assessment as CSV"
              disabled={!onExport}
              onClick={onExport ?? undefined}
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
      {children}
    </>
  );
}

/** Signed-out / expired / staff gate (Reports.dc.html `gate`). */
export function ReportGate({
  title,
  body,
  cta,
  alert,
}: {
  title: string;
  body: string;
  cta?: string;
  alert?: boolean;
}) {
  return (
    <MessageCard
      kind="locked"
      title={title}
      alert={alert}
      actions={
        <>
          {cta ? (
            <Link className="jt-pbtn jt-pbtn--primary" to="/login">
              {cta}
            </Link>
          ) : null}
          <Link className="jt-pbtn jt-pbtn--glass" to="/account">
            Back to dashboard
          </Link>
        </>
      }
    >
      <p>{body}</p>
    </MessageCard>
  );
}

/** Footer link under the report. */
export function ReportFooter({ account }: { account: boolean }) {
  return (
    <p className="jt-rp-foot">
      {account ? (
        <Link to="/account">Back to restaurant dashboard</Link>
      ) : (
        <Link to="/inventory/live">View saved inventory</Link>
      )}
    </p>
  );
}
