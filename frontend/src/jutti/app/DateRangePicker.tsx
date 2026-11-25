import { useEffect, useRef } from 'react';
import '../styles';
import './daterange.css';
import { cx } from '../components/cx';
import { Icon } from './Icon';
import { ICONS } from './nav';
import { Sheet } from './Sheet';
import type { DateRangeValue } from './dateRange';
import {
  useDateRangePicker,
  type DateRangePickerState,
} from './useDateRangePicker';
import { useIsPhone } from './useMediaQuery';

export interface DateRangePickerProps {
  value: DateRangeValue;
  onChange: (value: DateRangeValue) => void;
  /** Phone sheet title. */
  title?: string;
  /** Desktop popover accessible name. */
  dialogLabel?: string;
  /** Apply button text. */
  applyLabel?: string;
  /** Clock override (tests, demo data). */
  today?: Date;
  className?: string;
}

/**
 * DaylightGlass "Sales dates" picker: a pill trigger opening a dark Control Center
 * popover (presets, Monday-first month, future days disabled, compare mode, draft vs
 * applied). On phone the trigger is a full-width pill and the picker is a bottom sheet.
 */
export function DateRangePicker({
  value,
  onChange,
  title = 'Sales dates',
  dialogLabel = 'Choose sales dates',
  applyLabel = 'Show sales',
  today,
  className,
}: DateRangePickerProps) {
  const state = useDateRangePicker({ value, onChange, today });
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
    <span ref={wrapRef} className={cx('jt-dr', className)}>
      <button
        type="button"
        className="jt-dr__trigger"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={state.toggle}
      >
        <Icon d={ICONS.calendar} size={15} strokeWidth={1.9} />
        <span className="jt-dr__range">{state.label}</span>
        {state.compareLabel ? (
          <span className="jt-dr__cmp">{state.compareLabel}</span>
        ) : null}
        <Icon
          d={ICONS.chevronDown}
          size={14}
          strokeWidth={2.2}
          className={cx('jt-dr__chev', open && 'jt-dr__chev--open')}
        />
      </button>
      {open && !phone ? (
        <div
          className="jt-dr__pop jt-cc mg-smoke"
          role="dialog"
          aria-label={dialogLabel}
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
          <div className="jt-dr__foot">
            <CompareGroup state={state} />
            <span className="jt-dr__draft">{state.draftText}</span>
            <button type="button" className="jt-dr__cancel" onClick={close}>
              Cancel
            </button>
            <button
              type="button"
              className="jt-dr__apply"
              onClick={state.apply}
            >
              {applyLabel}
            </button>
          </div>
        </div>
      ) : null}
      <Sheet open={open && phone} onClose={close} title={title}>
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
        <CompareGroup state={state} phone />
        <span className="jt-dr__draft jt-dr__draft--sheet">
          {state.draftText}
        </span>
        <button
          type="button"
          className="jt-dr__apply jt-dr__apply--sheet"
          onClick={state.apply}
        >
          {applyLabel}
        </button>
      </Sheet>
    </span>
  );
}

function CompareGroup({
  state,
  phone = false,
}: {
  state: DateRangePickerState;
  phone?: boolean;
}) {
  return (
    <div
      role="group"
      aria-label="Compare to"
      className={cx('jt-dr__compare', phone && 'jt-dr__compare--sheet')}
    >
      {state.compareOptions.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.pressed}
          className={cx('jt-dr__cmp-btn', o.pressed && 'jt-dr__cmp-btn--on')}
          onClick={o.pick}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function MonthGrid({ state }: { state: DateRangePickerState }) {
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
              aria-label={d.aria}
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
