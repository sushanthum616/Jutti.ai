import { useEffect, useRef, useState } from 'react';
import { Sheet, useIsPhone } from '../../jutti/app';
import { cx } from '../../jutti/components/cx';
import type { MenuItem } from './shortageApi';
import { menuName } from './menuName';

function Choices({
  items,
  currency,
  onPick,
  sheet,
}: {
  items: MenuItem[];
  currency: string;
  onPick: (m: MenuItem) => void;
  sheet: boolean;
}) {
  const money = (price: string) => {
    try {
      return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency,
      }).format(Number(price));
    } catch {
      return `${price} ${currency}`;
    }
  };
  return (
    <div className={cx('jt-sh-choices', sheet && 'jt-sh-choices--sheet')}>
      {items.map((m) => (
        <button
          key={m.id}
          type="button"
          className="jt-sh-choice"
          onClick={() => onPick(m)}
        >
          <span className="jt-sh-choice__text">
            <span className="jt-sh-choice__name">{menuName(m)}</span>
            <span className="jt-sh-choice__meta">
              <span className="jt-inv-mono">#{m.id}</span>
              {m.category.trim() ? ` · ${m.category}` : ''} · {money(m.price)}
            </span>
          </span>
          <span
            className={cx(
              'jt-sh-choice__act',
              !m.is_active && 'jt-sh-choice__act--off',
            )}
          >
            {m.is_active ? 'Active' : 'Inactive'}
          </span>
        </button>
      ))}
      {items.length === 0 ? (
        <span className="jt-sh-none">No more menu items match.</span>
      ) : null}
    </div>
  );
}

/**
 * "Add menu item" chooser: dark popover under the button on desktop, bottom sheet on
 * phone. Lists saved menu items not yet in the plan; a search narrows by name or id.
 */
export function MenuItemPicker({
  open,
  onClose,
  items,
  currency,
  onPick,
}: {
  open: boolean;
  onClose: () => void;
  items: MenuItem[];
  currency: string;
  onPick: (m: MenuItem) => void;
}) {
  const phone = useIsPhone();
  const [find, setFind] = useState('');
  const popRef = useRef<HTMLDivElement>(null);
  const findRef = useRef<HTMLInputElement>(null);
  const needle = find.toLowerCase().trim();
  const shown = items.filter((m) =>
    `${m.name} ${m.id}`.toLowerCase().includes(needle),
  );
  const pick = (m: MenuItem) => {
    setFind('');
    onPick(m);
  };

  useEffect(() => {
    if (!open || phone) return;
    findRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    const onDown = (e: MouseEvent) => {
      const wrap = popRef.current?.parentElement;
      if (wrap && !wrap.contains(e.target as Node)) onClose();
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
    };
  }, [open, phone, onClose]);

  if (!open) return null;
  const search = (id: string, className: string) => (
    <>
      <label htmlFor={id} className="jt-inv-sr">
        Find a menu item
      </label>
      <input
        id={id}
        ref={phone ? undefined : findRef}
        type="search"
        className={className}
        value={find}
        onChange={(e) => setFind(e.target.value)}
        placeholder="Find a menu item…"
        autoComplete="off"
      />
    </>
  );
  if (phone)
    return (
      <Sheet open onClose={onClose} title="Add a menu item">
        {search('sh-find-m', 'jt-sh-find')}
        <Choices items={shown} currency={currency} onPick={pick} sheet />
      </Sheet>
    );
  return (
    <div
      ref={popRef}
      className="jt-sh-pop jt-cc mg-smoke"
      role="dialog"
      aria-label="Choose a menu item"
    >
      {search('sh-find', 'jt-sh-find')}
      <Choices items={shown} currency={currency} onPick={pick} sheet={false} />
    </div>
  );
}
