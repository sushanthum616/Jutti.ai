import { useState } from 'react';
import { SyncChip } from '../../jutti';
import {
  BriefingSlab,
  Icon,
  NotificationBell,
  PageHeader,
  PhoneHeader,
  PhoneHeaderButton,
  Sheet,
  SheetModule,
  SlabHighlight,
} from '../../jutti/app';
import { ALL_CAPABILITIES } from '../../types/phaseAContracts';
import { BackendCheck } from './BackendCheck';
import {
  CAPABILITY_LABELS,
  CONNECTION_STATE_META,
  PHASE_A_DATA_SOURCES,
  SUPPORT_LABELS,
  summarizeCapabilities,
  type DataSourceDescriptor,
} from './posContracts';
import '../finance/page-kit.css';
import './connection.css';

const REFRESH = 'M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7';
const ARROW = 'M7 17L17 7M9 7h8v8';
const CONNECTED = 0;

function CapabilitySheet({
  source,
  onClose,
}: {
  source: DataSourceDescriptor | null;
  onClose: () => void;
}) {
  if (!source || !source.capabilities) return null;
  const state = source.snapshot?.state ?? 'DISCONNECTED';
  const stateMeta = CONNECTION_STATE_META[state];
  const counts = summarizeCapabilities(source.capabilities);
  return (
    <Sheet
      open
      onClose={onClose}
      width={540}
      title={`${source.name} contract & capabilities`}
      subtitle={`${stateMeta.label} · ${counts.supported} supported · ${counts.unverified} unverified · ${counts.unsupported} unsupported`}
      footer={
        <button type="button" className="jt-od__done" onClick={onClose}>
          Close
        </button>
      }
    >
      <SheetModule className="jt-cn-cap-summary">
        <div className="jt-cn-cap-summary__row">
          <span className="jt-cn-cap-summary__label">Connection state</span>
          <span className={`jt-pk-pill jt-pk-pill--${stateMeta.pillTone}`}>
            {stateMeta.label}
          </span>
        </div>
        <p className="jt-cn-cap-summary__copy">{stateMeta.summary}</p>
        <p className="jt-cn-cap-summary__copy">
          <strong>Auth method:</strong> {source.authSummary}
        </p>
        <p className="jt-cn-cap-summary__copy">{source.boundaryNote}</p>
      </SheetModule>
      <SheetModule>
        <dl className="jt-cn-cap-list" aria-label="Provider capabilities">
          {ALL_CAPABILITIES.map((cap) => {
            const support = source.capabilities![cap];
            const meta = SUPPORT_LABELS[support];
            return (
              <div key={cap} className="jt-cn-cap-row">
                <dt>{CAPABILITY_LABELS[cap]}</dt>
                <dd>
                  <span className={`jt-pk-pill jt-pk-pill--${meta.tone}`}>
                    {meta.label}
                  </span>
                </dd>
              </div>
            );
          })}
        </dl>
      </SheetModule>
      <p className="jt-cn-cap-note">
        Phase A capability boundary: OAuth tokens and credentials are never
        exposed to the browser, and no live provider endpoint is enabled yet.
      </p>
    </Sheet>
  );
}

/**
 * Data sources from the design, aligned with Phase A POS capability contracts.
 * The current backend has no OAuth (Square, QuickBooks) or credential (Toast)
 * endpoints, so every source stays visibly "Not connected" and its connect
 * action is disabled with the reason. Nothing here pretends to sync.
 */
function DataSources({
  onInspect,
}: {
  onInspect: (source: DataSourceDescriptor) => void;
}) {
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
      {PHASE_A_DATA_SOURCES.map((p, k) => {
        const stateMeta =
          CONNECTION_STATE_META[p.snapshot?.state ?? 'DISCONNECTED'];
        return (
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
                  <span
                    className={`jt-pk-pill jt-pk-pill--${stateMeta.pillTone}`}
                  >
                    {stateMeta.label}
                  </span>
                </span>
                <span className="jt-cn-source__role">{p.role}</span>
              </div>
              <div className="jt-cn-source__acts">
                {p.capabilities ? (
                  <button
                    type="button"
                    className="jt-pk-btn jt-pk-btn--small-glass"
                    onClick={() => onInspect(p)}
                  >
                    Capabilities
                  </button>
                ) : null}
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
              {p.how}. Not available yet: this backend has no connection
              endpoint for {p.name}.
            </span>
          </div>
        );
      })}
    </section>
  );
}

export default function ConnectionPage() {
  const [inspecting, setInspecting] = useState<DataSourceDescriptor | null>(
    null,
  );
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
      <DataSources onInspect={setInspecting} />
      <h2 className="jt-cn-dev">Developer</h2>
      <BackendCheck />
      <CapabilitySheet
        source={inspecting}
        onClose={() => setInspecting(null)}
      />
    </>
  );
}
