import { useEffect, useRef, useState } from 'react';
import {
  DEMO_TIMES,
  WEEK_HEADS,
  buildMonth,
  longDate,
  type Day,
} from './calendar';

type Props = { isPhone: boolean; onClose: () => void };

/**
 * "Schedule a demo" calendar (Auth.dc.html desktop modal / MAuth.dc.html bottom sheet).
 * Front-end only: there is no booking service, so "You're booked" is a local confirmation
 * and nothing is sent anywhere. Esc or the scrim closes it; focus moves in and back out.
 */
export function DemoDialog({ isPhone, onClose }: Props) {
  const [monthOffset, setMonthOffset] = useState(0);
  const [day, setDay] = useState<Day | null>(null);
  const [time, setTime] = useState<string | null>(null);
  const [booked, setBooked] = useState(false);
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      opener?.focus?.();
    };
  }, [onClose]);

  const month = buildMonth(new Date(), monthOffset, day);
  const dayText = day ? longDate(new Date(day.y, day.m, day.d)) : '';
  const ready = !!day && !!time;
  const confirmLabel = ready
    ? `Book ${time}`
    : isPhone
      ? 'Pick a day and time'
      : 'Choose a time';
  const bookedText = ready
    ? `${dayText} at ${time} PT · ${isPhone ? '30 min' : '30 minutes'}`
    : '';

  const times = (
    <div className={isPhone ? 'jt-au-times is-row' : 'jt-au-times'}>
      {DEMO_TIMES.map((t) => (
        <button
          key={t}
          type="button"
          aria-pressed={t === time}
          onClick={() => setTime(t)}
          className={t === time ? 'jt-au-time is-on' : 'jt-au-time'}
        >
          {t}
        </button>
      ))}
    </div>
  );

  const calendar = (
    <div className="jt-au-mod jt-au-cal">
      <div className="jt-au-cal__head">
        <span className="jt-au-cal__label">{month.label}</span>
        <button
          type="button"
          aria-label="Previous month"
          aria-disabled={month.prevOff}
          onClick={() => !month.prevOff && setMonthOffset(monthOffset - 1)}
          className="jt-au-cal__nav"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
            <path
              d="M15 6l-6 6 6 6"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
        <button
          type="button"
          aria-label="Next month"
          aria-disabled={month.nextOff}
          onClick={() => !month.nextOff && setMonthOffset(monthOffset + 1)}
          className="jt-au-cal__nav"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
            <path
              d="M9 6l6 6-6 6"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
      </div>
      <div className="jt-au-cal__grid">
        {WEEK_HEADS.map((h) => (
          <span key={h} className="jt-au-cal__wd">
            {h}
          </span>
        ))}
        {month.cells.map((c) => (
          <span key={c.key} className="jt-au-cal__cell">
            {c.isDay && (
              <button
                type="button"
                aria-label={c.aria}
                aria-pressed={c.selected}
                aria-disabled={c.off}
                onClick={() => {
                  if (c.off) return;
                  setDay(c.day);
                  setTime(null);
                }}
                className={
                  c.selected
                    ? 'jt-au-day is-on'
                    : c.off
                      ? 'jt-au-day is-off'
                      : 'jt-au-day'
                }
              >
                {c.label}
              </button>
            )}
          </span>
        ))}
      </div>
    </div>
  );

  const emailAndConfirm = (
    <>
      <div className="jt-au-field jt-au-dm__email">
        <label htmlFor="dm-email" className="jt-au-label jt-au-pl4">
          Email for the invite
        </label>
        <input
          id="dm-email"
          type="email"
          autoComplete="email"
          placeholder="you@example.com"
          className="jt-au-input"
        />
      </div>
      <button
        type="button"
        aria-disabled={!ready}
        onClick={() => ready && setBooked(true)}
        className={ready ? 'jt-au-confirm is-ready' : 'jt-au-confirm'}
      >
        {confirmLabel}
      </button>
    </>
  );

  return (
    <div
      className="jt-au-scrim"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="jt-cc jt-au-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="dm-title"
      >
        {isPhone && <span aria-hidden="true" className="jt-au-grab" />}
        <div className="jt-au-dm__head">
          <h2 id="dm-title" className="jt-au-dm__title">
            Schedule a demo
          </h2>
          <button
            ref={closeRef}
            type="button"
            aria-label="Close"
            onClick={onClose}
            className="jt-au-mod jt-au-close"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
              <path
                d="M6 6l12 12M18 6L6 18"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>

        {!booked && !isPhone && (
          <div className="jt-au-dm__body">
            {calendar}
            <div className="jt-au-mod jt-au-dm__side">
              <span className="jt-au-dm__day">
                {day ? dayText : 'Pick a day'}
              </span>
              {day ? (
                times
              ) : (
                <span className="jt-au-dm__hint">
                  Pick a weekday on the calendar to see open times. Times are
                  Pacific. Demos take 30 minutes.
                </span>
              )}
              {emailAndConfirm}
            </div>
          </div>
        )}

        {!booked && isPhone && (
          <div className="jt-au-dm__body is-phone">
            {calendar}
            {day && (
              <div className="jt-au-dm__pday">
                <span className="jt-au-dm__day">{dayText}</span>
                {times}
              </div>
            )}
            {emailAndConfirm}
          </div>
        )}

        {booked && (
          <div className="jt-au-mod jt-au-booked" role="status">
            <span className="jt-au-booked__ok">
              <svg
                width="26"
                height="26"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <path
                  d="M5 12.5l4.5 4.5L19 7.5"
                  pathLength={1}
                  fill="none"
                  stroke="#111114"
                  strokeWidth="2.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </span>
            <span className="jt-au-booked__t">You're booked</span>
            <span className="jt-au-booked__when">{bookedText}</span>
            {/* Design copy is "We'll email you a calendar invite." There is no booking
                service yet, so the page says plainly that nothing was sent. */}
            <span className="jt-au-booked__note">
              Preview only: no invite is sent from this page yet.
            </span>
            <button type="button" onClick={onClose} className="jt-au-done">
              Done
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
