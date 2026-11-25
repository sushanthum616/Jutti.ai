import { useEffect, useRef, useState } from 'react';
import { Icon, Sheet, useIsPhone } from '../../jutti/app';
import type { Takeaway } from './forecastModel';

type Item = Takeaway['items'][number];

function Options({
  items,
  value,
  onPick,
  phone,
}: {
  items: ReadonlyArray<Item>;
  value: string;
  onPick: (key: string) => void;
  phone: boolean;
}) {
  return (
    <>
      {items.map((i) => {
        const on = i.menu_item_key === value;
        return (
          <button
            key={i.menu_item_key}
            type="button"
            role="option"
            aria-selected={on}
            className={on ? 'jt-fc-opt is-on' : 'jt-fc-opt'}
            data-phone={phone || undefined}
            onClick={() => onPick(i.menu_item_key)}
          >
            <span className="jt-fc-opt__text">
              <span className="jt-fc-opt__name">{i.name}</span>
              <span className="jt-fc-opt__sub">
                {i.restaurant_key} ·{' '}
                {i.validation_days
                  ? `${i.validation_days} validation days`
                  : 'not scored'}
              </span>
            </span>
          </button>
        );
      })}
    </>
  );
}

/** "Menu item" pill: dark Control Center listbox on desktop, bottom sheet on phone. */
export function ItemPicker({
  items,
  value,
  onPick,
}: {
  items: ReadonlyArray<Item>;
  value: string;
  onPick: (key: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const phone = useIsPhone();
  const wrapRef = useRef<HTMLSpanElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const current = items.find((i) => i.menu_item_key === value) ?? items[0];

  useEffect(() => {
    if (!open || phone) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      setOpen(false);
      triggerRef.current?.focus();
    };
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node))
        setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    wrapRef.current
      ?.querySelector<HTMLElement>('[aria-selected="true"]')
      ?.focus();
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
    };
  }, [open, phone]);

  const pick = (key: string) => {
    onPick(key);
    setOpen(false);
    triggerRef.current?.focus();
  };

  return (
    <span ref={wrapRef} className="jt-fc-pick">
      <button
        ref={triggerRef}
        type="button"
        className="jt-fc-pick__trigger"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="jt-fc-pick__label">Menu item</span>
        <span className="jt-fc-pick__value">{current?.name}</span>
        <Icon
          d="M6 9l6 6 6-6"
          size={14}
          strokeWidth={2.2}
          className={open ? 'jt-fc-pick__chev is-open' : 'jt-fc-pick__chev'}
        />
      </button>
      {open && !phone ? (
        <div
          role="listbox"
          aria-label="Forecast menu item"
          className="jt-fc-pick__menu jt-cc"
        >
          <Options items={items} value={value} onPick={pick} phone={false} />
        </div>
      ) : null}
      {phone ? (
        <Sheet
          open={open}
          onClose={() => setOpen(false)}
          title="Menu item"
          phoneOnly
        >
          <div
            role="listbox"
            aria-label="Forecast menu item"
            className="jt-fc-pick__list"
          >
            <Options items={items} value={value} onPick={pick} phone />
          </div>
        </Sheet>
      ) : null}
    </span>
  );
}
