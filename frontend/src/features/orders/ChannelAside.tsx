import { Link } from 'react-router-dom';
import { SourceChip } from '../../jutti';
import { Icon } from '../../jutti/app';
import { PAGE_ICONS, ToneChip } from './pageParts';
import { channelMix, deliveryInsight, type OrderRow } from './orderModel';

export type TipState = 'open' | 'saved' | 'dismissed';

/** "By channel" aside (demo source only: it needs channels and totals) + Analyst insight. */
export function ChannelAside({
  rows,
  tipState,
  onTip,
}: {
  rows: OrderRow[];
  tipState: TipState;
  onTip: (s: TipState) => void;
}) {
  const mix = channelMix(rows);
  const tip = deliveryInsight(rows);
  return (
    <aside className="jt-or-aside mg" aria-label="Order mix">
      <div className="jt-or-aside__head">
        <h2 className="jt-or-aside__title">By channel</h2>
        <span className="jt-or-sub">Completed orders · this sample</span>
      </div>
      <div className="jt-or-mix">
        {mix.map((m, i) => (
          <div key={m.label} className="jt-or-mix__row">
            <div className="jt-or-mix__top">
              <span className="jt-or-mix__label">{m.label}</span>
              <span className="jt-or-mix__nums">
                {m.count} · {m.revenue}
              </span>
            </div>
            <div className="jt-or-mix__track">
              <div
                className="jt-or-mix__bar"
                style={{ width: m.share, animationDelay: `${0.6 + i * 0.1}s` }}
              />
            </div>
          </div>
        ))}
      </div>

      {tip && tipState !== 'dismissed' ? (
        <div className="jt-insight">
          <div className="jt-insight__top">
            <span className="jt-insight__eyebrow">Insight · Analyst</span>
            <ToneChip tone="bad">{tip.stat}</ToneChip>
          </div>
          <span className="jt-insight__title">{tip.title}</span>
          <span className="jt-insight__body">{tip.body}</span>
          <div className="jt-insight__tags">
            <SourceChip kind="tag">Orders · POS</SourceChip>
            <SourceChip kind="tag">Delivery app · POS</SourceChip>
          </div>
          {tipState === 'open' ? (
            <div className="jt-insight__actions">
              <button
                type="button"
                className="jt-pbtn jt-pbtn--primary"
                onClick={() => onTip('saved')}
              >
                Save insight
              </button>
              <Link
                className="jt-pbtn jt-pbtn--glass"
                to={`/assistant?question=${encodeURIComponent('Why do delivery orders cancel more than other channels?')}`}
              >
                Ask why
              </Link>
              <button
                type="button"
                className="jt-pbtn jt-pbtn--ghost"
                onClick={() => onTip('dismissed')}
              >
                Dismiss
              </button>
            </div>
          ) : (
            <span role="status" className="jt-insight__saved">
              <Icon d={PAGE_ICONS.check} size={15} strokeWidth={2.6} />
              Saved to your briefing ·{' '}
              <button
                type="button"
                className="jt-insight__undo"
                onClick={() => onTip('open')}
              >
                Undo
              </button>
            </span>
          )}
        </div>
      ) : null}
    </aside>
  );
}
