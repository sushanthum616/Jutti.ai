import { useState, type CSSProperties, type FormEvent } from 'react';
import { Icon, Panel } from '../../jutti/app';
import { cx } from '../../jutti/components/cx';
import { Notice } from './InventoryStates';
import { MenuItemPicker } from './MenuItemPicker';
import { menuName } from './menuName';
import type { MenuItem } from './shortageApi';

export type DraftItem = { menuId: number; quantity: string };
export const MAX_PLAN_ITEMS = 100;
const MAX_QTY = 2147483647;
const badQty = (q: string) =>
  !/^\d+$/.test(q) || Number(q) < 1 || Number(q) > MAX_QTY;

/** Menu plan card (Shortages.dc.html "Menu plan"): numbered dishes with whole quantities. */
export function ShortagePlanPanel({
  draft,
  menus,
  currency,
  edit,
  inputError,
  onSubmit,
  previewDisabled,
}: {
  draft: DraftItem[];
  /** Current menu choices, or null while unknown. */
  menus: MenuItem[] | null;
  currency: string;
  edit: (items: DraftItem[]) => void;
  inputError: string | null;
  onSubmit: () => void;
  previewDisabled: boolean;
}) {
  const [picking, setPicking] = useState(false);
  const available = (menus ?? []).filter(
    (m) => !draft.some((d) => d.menuId === m.id),
  );
  const addOff = !menus || menus.length === 0 || draft.length >= MAX_PLAN_ITEMS;
  const setQty = (id: number, quantity: string) =>
    edit(draft.map((row) => (row.menuId === id ? { ...row, quantity } : row)));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };
  return (
    <Panel
      title="Menu plan"
      ariaLabel="Menu plan"
      className="jt-inv-panel jt-inv-panel--h22 jt-sh-plan"
      delay={0.4}
      actions={
        <span className="jt-sh-count">
          {draft.length} / {MAX_PLAN_ITEMS} items
        </span>
      }
    >
      <span className="jt-sh-caption">
        Saved menu items and whole quantities. No dates.
      </span>
      <form className="jt-sh-form" onSubmit={submit} noValidate>
        {draft.length > 0 ? (
          <ol className="jt-sh-list">
            {draft.map((item, i) => {
              const menu = menus?.find((m) => m.id === item.menuId);
              const name = menu
                ? menuName(menu)
                : menus
                  ? 'Menu item unavailable'
                  : 'Menu item';
              const label = `${name} (menu #${item.menuId})`;
              const act = menu
                ? menu.is_active
                  ? { text: 'Active', tone: 'good' }
                  : { text: 'Inactive', tone: 'info' }
                : menus
                  ? { text: 'Unavailable', tone: 'bad' }
                  : null;
              const cur = /^\d+$/.test(item.quantity)
                ? Number(item.quantity)
                : 0;
              return (
                <li
                  key={item.menuId}
                  className="jt-sh-item"
                  style={
                    {
                      '--jt-inv-d': `${0.45 + Math.min(i, 10) * 0.05}s`,
                    } as CSSProperties
                  }
                >
                  <span className="jt-sh-item__n" aria-hidden="true">
                    {i + 1}
                  </span>
                  <span className="jt-sh-item__text">
                    <span className="jt-sh-item__name">{name}</span>
                    <span className="jt-sh-item__meta">
                      <span className="jt-inv-mono">Menu #{item.menuId}</span>
                      {act ? (
                        <span
                          className={`jt-inv-chip jt-inv-chip--${act.tone}`}
                        >
                          {act.text}
                        </span>
                      ) : null}
                    </span>
                  </span>
                  <span className="jt-sh-stepper">
                    <button
                      type="button"
                      className="jt-sh-step"
                      aria-label={`Decrease ${label}`}
                      onClick={() =>
                        setQty(item.menuId, String(Math.max(1, cur - 1)))
                      }
                    >
                      −
                    </button>
                    <input
                      className="jt-sh-qty"
                      aria-label={`Whole quantity for ${label}`}
                      inputMode="numeric"
                      type="text"
                      autoComplete="off"
                      value={item.quantity}
                      aria-invalid={!!inputError && badQty(item.quantity)}
                      onChange={(e) => setQty(item.menuId, e.target.value)}
                    />
                    <button
                      type="button"
                      className="jt-sh-step"
                      aria-label={`Increase ${label}`}
                      onClick={() => setQty(item.menuId, String(cur + 1))}
                    >
                      +
                    </button>
                  </span>
                  <button
                    type="button"
                    className="jt-sh-remove"
                    aria-label={`Remove ${label} from plan`}
                    onClick={() =>
                      edit(draft.filter((row) => row.menuId !== item.menuId))
                    }
                  >
                    <Icon
                      d="M6 6l12 12M18 6L6 18"
                      size={14}
                      strokeWidth={2.2}
                    />
                  </button>
                </li>
              );
            })}
          </ol>
        ) : (
          <div className="jt-sh-empty">
            No dishes yet. Add a menu item to start a plan.
          </div>
        )}
        <div className="jt-sh-add">
          <button
            type="button"
            className="jt-inv-btn jt-inv-btn--glass"
            aria-haspopup="dialog"
            aria-expanded={picking}
            aria-disabled={addOff}
            onClick={() => !addOff && setPicking((p) => !p)}
          >
            <Icon d="M12 5v14M5 12h14" size={16} strokeWidth={2.2} />
            Add menu item
          </button>
          <MenuItemPicker
            open={picking && !addOff}
            onClose={() => setPicking(false)}
            items={available}
            currency={currency}
            onPick={(m) => {
              setPicking(false);
              edit([...draft, { menuId: m.id, quantity: '' }]);
            }}
          />
        </div>
        {inputError ? <Notice tone="error">{inputError}</Notice> : null}
        <button
          type="submit"
          className={cx('jt-sh-preview-btn')}
          disabled={previewDisabled}
        >
          Preview shortages
        </button>
      </form>
      <span className="jt-inv-caption">
        {draft.length} / {MAX_PLAN_ITEMS} items. Inactive items stay visible.
        This doesn’t authorize a sale. Editing the plan clears the last result.
      </span>
    </Panel>
  );
}
