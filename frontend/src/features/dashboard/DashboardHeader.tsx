import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import {
  Icon,
  ICONS,
  NotificationBell,
  PageHeader,
  PhoneHeader,
  useIsPhone,
} from '../../jutti/app';
import { AskForm } from './AskForm';

interface DashboardHeaderProps {
  /** Restaurant chooser: desktop segmented group (rendered only on desktop). */
  scope?: ReactNode;
  /** Restaurant chooser for phone (a PillRow), rendered only on phone. */
  phoneScope?: ReactNode;
  /** The sales DateRangePicker (one instance, placed per breakpoint). */
  picker: ReactNode;
  sync?: ReactNode;
  /** Primary action at the end of the desktop header (Export report). */
  action?: ReactNode;
}

/**
 * DaylightGlass header: desktop frosted bar (scope, dates, sync chip | search, bell,
 * action) and the phone header ("Home" + Ask + bell) with scope pills and the
 * full-width date pill underneath.
 */
export function DashboardHeader({
  scope,
  phoneScope,
  picker,
  sync,
  action,
}: DashboardHeaderProps) {
  const phone = useIsPhone();
  return (
    <>
      <PageHeader
        left={
          phone ? null : (
            <>
              {scope}
              {picker}
              {sync}
            </>
          )
        }
        right={
          <>
            <AskForm
              role="search"
              className="jt-dash-search"
              fieldClassName="jt-dash-search__field"
              inputClassName="jt-dash-search__input"
              label="Search or ask JUTTI.AI"
              placeholder="Search or ask JUTTI.AI…"
            />
            {phone ? null : <NotificationBell />}
            {action}
          </>
        }
      />
      <PhoneHeader
        title="Home"
        actions={
          <>
            <Link
              to="/assistant"
              aria-label="Ask JUTTI.AI"
              className="jt-round-glass"
            >
              <Icon d={ICONS.chat} size={18} />
            </Link>
            {phone ? <NotificationBell variant="phone" /> : null}
          </>
        }
      />
      {phone ? (
        <div className="jt-dash-phone-controls">
          {phoneScope}
          {picker}
        </div>
      ) : null}
    </>
  );
}
