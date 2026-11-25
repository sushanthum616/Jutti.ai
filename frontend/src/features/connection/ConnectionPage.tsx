import { SyncChip } from '../../jutti';
import {
  BriefingSlab,
  Icon,
  NotificationBell,
  PageHeader,
  PhoneHeader,
  PhoneHeaderButton,
  SlabHighlight,
} from '../../jutti/app';
import { BackendCheck } from './BackendCheck';
import '../finance/page-kit.css';
import './connection.css';

const REFRESH = 'M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7';
const ARROW = 'M7 17L17 7M9 7h8v8';

/**
 * Data sources from the design. The current backend has no OAuth (Square, QuickBooks)
 * or credential (Toast) endpoints, so every source stays visibly "Not connected" and its
 * connect action is disabled with the reason. Nothing here pretends to sync.
 */
const SOURCES = [
  {
    num: '01',
    mono: 'Sq',
    name: 'Square',
    role: 'POS · sales, menu items and hourly sales',
    how: 'You’ll sign in on Square and approve read-only access',
  },
  {
    num: '02',
    mono: 'QB',
    name: 'QuickBooks',
    role: 'Accounting · invoices, payroll, food and operating costs',
    how: 'You’ll sign in on QuickBooks and approve read-only access',
  },
  {
    num: '03',
    mono: 'T',
    name: 'Toast',
    role: 'POS · sales and menu items',
    how: 'You’ll add the client ID and secret from Toast Web › Integrations › API access',
  },
] as const;
const CONNECTED = 0;

function DataSources() {
  return (
    <section
      className="jt-panel mg jt-pk-dense jt-cn-sources"
      aria-label="Data sources"
    >
      <div className="jt-cn-head">
        <h2 className="jt-cn-h2">Data sources</h2>
        <span className="jt-cn-sub">
          Read-only access · disconnect any time
        </span>
      </div>
      {SOURCES.map((p, k) => (
        <div
          key={p.name}
          className="jt-cn-source"
          style={{ animationDelay: `${0.5 + k * 0.08}s` }}
        >
          <div className="jt-cn-source__row">
            <span className="jt-only-desk jt-cn-source__num">{p.num}</span>
            <span className="jt-cn-source__mono" aria-hidden="true">
              {p.mono}
            </span>
            <div className="jt-cn-source__text">
              <span className="jt-cn-source__title">
                <span className="jt-cn-source__name">{p.name}</span>
                <span className="jt-pk-pill jt-pk-pill--warn">
                  Not connected
                </span>
              </span>
              <span className="jt-cn-source__role">{p.role}</span>
            </div>
            <div className="jt-cn-source__acts">
              <button
                type="button"
                className="jt-pk-btn jt-pk-btn--small-black"
                disabled
                aria-describedby={`cn-why-${k}`}
              >
                Connect {p.name}
                <Icon d={ARROW} size={14} strokeWidth={2} />
              </button>
            </div>
          </div>
          <span id={`cn-why-${k}`} className="jt-cn-source__note">
            {p.how}. Not available yet: this backend has no connection endpoint
            for {p.name}.
          </span>
        </div>
      ))}
    </section>
  );
}

export default function ConnectionPage() {
  return (
    <>
      <PageHeader
        left={<SyncChip className="jt-cn-sync">No sources connected</SyncChip>}
        right={<NotificationBell />}
      />
      <PhoneHeader
        title="Connections"
        actions={
          <>
            <PhoneHeaderButton
              label="Sync all sources now"
              aria-disabled="true"
              className="jt-cn-dim"
            >
              <Icon d={REFRESH} size={18} strokeWidth={1.9} />
            </PhoneHeaderButton>
            <NotificationBell variant="phone" />
          </>
        }
      />
      <span className="jt-only-phone jt-cn-phone-sync">
        <span className="jt-cn-phone-sync__dot" aria-hidden="true" />
        No sources connected
      </span>
      <BriefingSlab
        ariaLabel="Connection status"
        className="jt-cn-slab"
        eyebrow="Connections"
        title={
          <>
            Nothing is connected yet.{' '}
            <SlabHighlight>Start with your POS.</SlabHighlight>
          </>
        }
        body="JUTTI.AI reads sales from your POS and costs from QuickBooks. It never writes back to them."
        actions={
          <>
            <button
              type="button"
              className="jt-pk-btn jt-pk-btn--white jt-cn-syncall"
              disabled
            >
              Sync all now
            </button>
            <span className="jt-cn-count">
              {CONNECTED} of 3 sources connected
            </span>
          </>
        }
      />
      <DataSources />
      <h2 className="jt-cn-dev">Developer</h2>
      <BackendCheck />
    </>
  );
}
