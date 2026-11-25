import { useEffect, useRef } from 'react';
import { ICONS, Icon, Sheet, useIsPhone } from '../../jutti/app';
import '../../jutti/app/daterange.css';
import { cx } from '../../jutti/components/cx';
import { MAX_DAYS, type UsageRangeState } from './useUsageRange';

function MonthGrid({ state }: { state: UsageRangeState }) {
  const { month } = state;
  return (
    <div className="jt-dr__cal">
      <div className="jt-dr__cal-head">
        <span className="jt-dr__month">{month.label}</span>
        <button
          type="button"
          aria-label="Previous month"
          aria-disabled={!month.canPrev}
          className="jt-dr__nav"
          onClick={state.prevMonth}
        >
          <Icon d={ICONS.chevronLeft} size={16} strokeWidth={2.2} />
        </button>
        <button
          type="button"
          aria-label="Next month"
          aria-disabled={!month.canNext}
          className="jt-dr__nav"
          onClick={state.nextMonth}
        >
          <Icon d={ICONS.chevronRight} size={16} strokeWidth={2.2} />
        </button>
      </div>
      <div className="jt-dr__grid">
        {['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].map((h) => (
          <span key={h} className="jt-dr__head" aria-hidden="true">
            {h}
          </span>
        ))}
        {Array.from({ length: month.lead }, (_, i) => (
          <span key={`lead-${i}`} className="jt-dr__cell" />
        ))}
        {month.days.map((d) => (
          <span
            key={d.key}
            className={cx('jt-dr__cell', d.band && `jt-dr__cell--${d.band}`)}
          >
            <button
              type="button"
              aria-label={
                d.future
                  ? d.aria.replace(', no sales yet', ', not yet')
                  : d.aria
              }
              aria-pressed={d.pressed}
              aria-disabled={d.future}
              className={cx(
                'jt-dr__day',
                d.edge && 'jt-dr__day--edge',
                d.future && 'jt-dr__day--future',
                d.today && !d.edge && 'jt-dr__day--today',
              )}
              onClick={d.future ? undefined : () => state.pick(d.key)}
            >
              {d.label}
            </button>
          </span>
        ))}
      </div>
    </div>
  );
}

function RangeError({ text }: { text: string }) {
  if (!text) return null;
  return (
    <p role="alert" className="jt-co-dp-error">
      {text}
    </p>
  );
}

/** Trigger pill + desktop popover / phone sheet. */
export function UsageDatePicker({
  state,
  timeZone,
}: {
  state: UsageRangeState;
  timeZone: string;
}) {
  const phone = useIsPhone();
  const wrapRef = useRef<HTMLSpanElement>(null);
  const { open, close } = state;

  useEffect(() => {
    if (!open || phone) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close();
    };
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node))
        close();
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
    };
  }, [open, phone, close]);

  return (
    <span ref={wrapRef} className="jt-dr jt-co-dr">
      <button
        type="button"
        className="jt-dr__trigger"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={state.toggle}
      >
        <Icon d={ICONS.calendar} size={15} strokeWidth={1.9} />
        <span className="jt-dr__range">{state.label}</span>
        {state.days ? <span className="jt-dr__cmp">{state.days}</span> : null}
        <Icon
          d={ICONS.chevronDown}
          size={14}
          strokeWidth={2.2}
          className={cx('jt-dr__chev', open && 'jt-dr__chev--open')}
        />
      </button>
      {open && !phone ? (
        <div
          className="jt-dr__pop jt-cc mg-smoke jt-co-pop"
          role="dialog"
          aria-label="Choose usage dates"
        >
          <div className="jt-dr__row">
            <div
              role="group"
              aria-label="Quick ranges"
              className="jt-dr__presets"
            >
              {state.presets.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  aria-pressed={p.pressed}
                  className={cx(
                    'jt-dr__preset',
                    p.pressed && 'jt-dr__preset--on',
                  )}
                  onClick={p.pick}
                >
                  {p.label}
                </button>
              ))}
            </div>
            <MonthGrid state={state} />
          </div>
          <RangeError text={state.error} />
          <div className="jt-dr__foot">
            <span className="jt-co-draft">
              <span className="jt-co-draft__main">{state.draftText}</span>
              <span className="jt-co-draft__sub">
                Calendar dates in {timeZone} · both days included · up to{' '}
                {MAX_DAYS} days
              </span>
            </span>
            <button
              type="button"
              className="jt-dr__cancel jt-co-btn44"
              onClick={close}
            >
              Cancel
            </button>
            <button
              type="button"
              className="jt-dr__apply jt-co-btn44"
              aria-disabled={state.applyOff}
              onClick={state.applyOff ? undefined : state.apply}
            >
              Load usage
            </button>
          </div>
        </div>
      ) : null}
      <Sheet open={open && phone} onClose={close} title="Usage dates">
        <div role="group" aria-label="Quick ranges" className="jt-dr__chips">
          {state.presets.map((p) => (
            <button
              key={p.label}
              type="button"
              aria-pressed={p.pressed}
              className={cx('jt-dr__chip', p.pressed && 'jt-dr__chip--on')}
              onClick={p.pick}
            >
              {p.label}
            </button>
          ))}
        </div>
        <MonthGrid state={state} />
        <RangeError text={state.error} />
        <span className="jt-dr__draft jt-dr__draft--sheet">
          {state.draftText}
        </span>
        <button
          type="button"
          className="jt-dr__apply jt-dr__apply--sheet"
          aria-disabled={state.applyOff}
          onClick={state.applyOff ? undefined : state.apply}
        >
          Show usage
        </button>
      </Sheet>
    </span>
  );
}
