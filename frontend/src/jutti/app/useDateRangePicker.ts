import { useMemo, useState } from 'react';
import {
  COMPARE_OPTIONS,
  COMPARE_TEXT,
  buildMonth,
  draftText,
  isoToKey,
  keyToIso,
  monthOffset,
  pickDay,
  presetDefs,
  presetMatches,
  rangeText,
  type CompareMode,
  type DateRangeValue,
  type DraftRange,
} from './dateRange';

export interface UseDateRangePickerOptions {
  /** The applied range (controlled). */
  value: DateRangeValue;
  /** Called with the new range when the user presses the apply button. */
  onChange: (value: DateRangeValue) => void;
  /** Clock override for tests/demo data. Defaults to now. */
  today?: Date;
}

/**
 * State for the "Sales dates" picker: the applied value stays untouched while the user
 * edits a draft (range + compare mode + visible month); apply commits it, cancel drops it.
 */
export function useDateRangePicker({
  value,
  onChange,
  today: todayProp,
}: UseDateRangePickerOptions) {
  const today = useMemo(() => todayProp ?? new Date(), [todayProp]);
  const applied = useMemo(() => {
    const s = isoToKey(value.start);
    const e = isoToKey(value.end);
    if (s === null || e === null) {
      const week = presetDefs(today)[2];
      return { s: week.s, e: week.e };
    }
    return { s, e };
  }, [value.start, value.end, today]);

  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<DraftRange>(applied);
  const [compare, setCompare] = useState<CompareMode>(value.compare);
  const [offset, setOffset] = useState(0);

  const presets = useMemo(() => presetDefs(today), [today]);
  const month = useMemo(
    () => buildMonth(offset, draft, today),
    [offset, draft, today],
  );

  const openPicker = () => {
    setDraft(applied);
    setCompare(value.compare);
    setOffset(monthOffset(applied.e, today));
    setOpen(true);
  };

  return {
    open,
    openPicker,
    close: () => setOpen(false),
    toggle: () => (open ? setOpen(false) : openPicker()),
    /** "Nov 24 – Nov 30" for the trigger button. */
    label: rangeText(applied.s, applied.e, today),
    /** "vs previous period" (empty for None). */
    compareLabel: COMPARE_TEXT[value.compare],
    presets: presets.map((p) => ({
      label: p.label,
      pressed: presetMatches(draft, p),
      pick: () => {
        setDraft({ s: p.s, e: p.e });
        setOffset(monthOffset(p.e, today));
      },
    })),
    compareOptions: COMPARE_OPTIONS.map((o) => ({
      ...o,
      pressed: o.id === compare,
      pick: () => setCompare(o.id),
    })),
    month,
    pick: (key: number) => setDraft((d) => pickDay(d, key)),
    prevMonth: () => month.canPrev && setOffset((o) => o - 1),
    nextMonth: () => month.canNext && setOffset((o) => o + 1),
    draftText: draftText(draft, today),
    apply: () => {
      const end = draft.e ?? draft.s;
      setOpen(false);
      onChange({ start: keyToIso(draft.s), end: keyToIso(end), compare });
    },
  };
}

export type DateRangePickerState = ReturnType<typeof useDateRangePicker>;
