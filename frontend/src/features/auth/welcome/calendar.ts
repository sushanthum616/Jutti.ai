/**
 * Demo-booking calendar (Auth.dc.html `calendar()`): weekdays from today on are bookable,
 * up to two months ahead. Pure functions so the rules are easy to test.
 */
export const MAX_MONTH_OFFSET = 2;
export const WEEK_HEADS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];
export const DEMO_TIMES = [
  '9:30 AM',
  '11:00 AM',
  '12:30 PM',
  '2:00 PM',
  '3:30 PM',
  '5:00 PM',
];

export type Day = { y: number; m: number; d: number };
export type CalendarCell =
  | { isDay: false; key: string }
  | {
      isDay: true;
      key: string;
      day: Day;
      label: string;
      aria: string;
      off: boolean;
      selected: boolean;
    };

export const longDate = (date: Date) =>
  date.toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  });

export function sameDay(a: Day | null, b: Day) {
  return !!a && a.y === b.y && a.m === b.m && a.d === b.d;
}

export function buildMonth(today: Date, offset: number, selected: Day | null) {
  const start = new Date(
    today.getFullYear(),
    today.getMonth(),
    today.getDate(),
  );
  const view = new Date(start.getFullYear(), start.getMonth() + offset, 1);
  const y = view.getFullYear();
  const m = view.getMonth();
  const count = new Date(y, m + 1, 0).getDate();
  const cells: CalendarCell[] = Array.from(
    { length: view.getDay() },
    (_, i) => ({
      isDay: false as const,
      key: `lead-${i}`,
    }),
  );
  for (let d = 1; d <= count; d++) {
    const date = new Date(y, m, d);
    const wd = date.getDay();
    const off = date < start || wd === 0 || wd === 6;
    const day = { y, m, d };
    cells.push({
      isDay: true,
      key: `d-${d}`,
      day,
      label: String(d),
      aria: longDate(date) + (off ? ', unavailable' : ''),
      off,
      selected: sameDay(selected, day),
    });
  }
  return {
    label: view.toLocaleDateString('en-US', { month: 'long', year: 'numeric' }),
    cells,
    prevOff: offset <= 0,
    nextOff: offset >= MAX_MONTH_OFFSET,
  };
}
