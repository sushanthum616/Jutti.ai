import { useCallback, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import { Badge, PageHeading, Panel, ResourceState } from '../../components/UI';
import { useRestaurant } from '../../app/restaurantContext';
import { useResource } from '../../hooks/useResource';
import { inventoryQuantity } from '../../utils/format';
import { getRestaurants, type Restaurant } from '../connection/api';
import {
  getMenuItems,
  previewShortages,
  shortagePlanSchema,
  type ShortagePlan,
  type MenuItem,
} from './shortageApi';

function PreviewResult({
  restaurant,
  plan,
  menus,
}: {
  restaurant: Restaurant;
  plan: ShortagePlan;
  menus: MenuItem[];
}) {
  const loader = useCallback(
    (signal: AbortSignal) => previewShortages(restaurant.id, plan, signal),
    [restaurant.id, plan],
  );
  const { data, loading, error, retry } = useResource(loader);
  const dates = new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: restaurant.timezone,
  });
  return (
    <Panel
      title="Shortage preview"
      action={
        <button className="button small" onClick={retry} disabled={loading}>
          <RefreshCw size={14} />
          Refresh preview
        </button>
      }
    >
      <div className="connection-note">
        <strong>Submitted plan</strong>
        <ul>
          {plan.items.map((item) => (
            <li key={item.menu_item_id}>
              {menus
                .find((menu) => menu.id === item.menu_item_id)
                ?.name.trim() || 'Name not recorded'}{' '}
              (#{item.menu_item_id}): {item.quantity} whole units
            </li>
          ))}
        </ul>
        Current recipes and saved stock · Undated what-if plan
      </div>
      <ResourceState {...{ loading, error, retry }} />
      {data && (
        <>
          <p className="connection-note">
            Saved stock timestamps in {restaurant.timezone}. Refreshing a
            preview does not make an old balance current.
          </p>
          <div
            className="table-scroll"
            role="region"
            aria-label="Ingredient shortage results"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Ingredient</th>
                  <th scope="col">Required</th>
                  <th scope="col">Saved stock</th>
                  <th scope="col">Shortage</th>
                  <th scope="col">Unit</th>
                  <th scope="col">Status</th>
                  <th scope="col">Stock updated</th>
                </tr>
              </thead>
              <tbody>
                {data.ingredients.map((row) => (
                  <tr key={row.ingredient_id}>
                    <th scope="row">
                      <span className="live-ingredient-name">
                        {row.name.trim() ? row.name : 'Name not recorded'}
                      </span>
                      <small className="muted">
                        Ingredient #{row.ingredient_id}
                      </small>
                    </th>
                    <td className="text-strong">
                      {inventoryQuantity(row.required_quantity)}
                    </td>
                    <td>
                      {row.quantity_on_hand === null
                        ? 'Unknown'
                        : inventoryQuantity(row.quantity_on_hand)}
                    </td>
                    <td>
                      {row.shortage_quantity === null
                        ? 'Unknown'
                        : inventoryQuantity(row.shortage_quantity)}
                    </td>
                    <td style={{ whiteSpace: 'pre' }}>{row.unit}</td>
                    <td>
                      {row.status === 'unknown_stock'
                        ? 'Stock unknown'
                        : row.status === 'shortage'
                          ? 'Shortage for this plan'
                          : 'Sufficient for this plan'}
                    </td>
                    <td>
                      {row.stock_updated_at ? (
                        <time dateTime={row.stock_updated_at}>
                          {dates.format(new Date(row.stock_updated_at))}
                        </time>
                      ) : (
                        'No saved record'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Panel>
  );
}

type DraftItem = { menuId: number; quantity: string };
function PlanForm({ restaurant }: { restaurant: Restaurant }) {
  const loader = useCallback(
    (signal: AbortSignal) => getMenuItems(restaurant.id, signal),
    [restaurant.id],
  );
  const { data: menus, loading, error, retry } = useResource(loader);
  const [choice, setChoice] = useState('');
  const [draft, setDraft] = useState<DraftItem[]>([]);
  const [submitted, setSubmitted] = useState<ShortagePlan | null>(null);
  const [inputError, setInputError] = useState<string | null>(null);
  function edit(items: DraftItem[]) {
    setDraft(items);
    setSubmitted(null);
    setInputError(null);
  }
  function refreshMenus() {
    setSubmitted(null);
    setChoice('');
    setInputError(null);
    retry();
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    const parsed = shortagePlanSchema.safeParse({
      items: draft.map((item) => ({
        menu_item_id: item.menuId,
        quantity: /^\d+$/.test(item.quantity) ? Number(item.quantity) : NaN,
      })),
    });
    if (
      !parsed.success ||
      !menus ||
      draft.some((item) => !menus.some((menu) => menu.id === item.menuId))
    ) {
      setSubmitted(null);
      setInputError(
        'Choose 1–100 distinct menu items from this restaurant and enter whole quantities from 1 to 2147483647. Remove unavailable items before trying again.',
      );
      return;
    }
    setInputError(null);
    setSubmitted(parsed.data);
  }
  return (
    <>
      <Panel
        title="Manual menu plan"
        subtitle="Choose saved menu items and whole quantities. This plan has no reporting dates."
        action={
          <button
            className="button small"
            onClick={refreshMenus}
            disabled={loading}
          >
            <RefreshCw size={14} />
            Refresh menu choices
          </button>
        }
      >
        <ResourceState
          {...{ loading, error, retry: refreshMenus }}
          empty={menus?.length === 0}
          emptyTitle="No menu items yet"
          emptyDescription="Ask your backend teammate to provide menu items and complete recipes for this restaurant."
        />
        <form onSubmit={submit} className="shortage-plan-form">
          {menus && menus.length > 0 && (
            <div className="live-summary-form">
              <label>
                Menu item
                <select
                  aria-label="Menu item"
                  value={choice}
                  onChange={(e) => {
                    setChoice(e.target.value);
                    setSubmitted(null);
                  }}
                >
                  <option value="">Choose a menu item</option>
                  {menus
                    .filter(
                      (menu) => !draft.some((item) => item.menuId === menu.id),
                    )
                    .map((menu) => (
                      <option key={menu.id} value={menu.id}>
                        {menu.name.trim() ? menu.name : 'Name not recorded'} (#
                        {menu.id}) · {menu.is_active ? 'Active' : 'Inactive'}
                      </option>
                    ))}
                </select>
              </label>
              <button
                type="button"
                className="button"
                disabled={!choice || draft.length >= 100}
                onClick={() => {
                  const menu = menus.find((item) => String(item.id) === choice);
                  if (menu) {
                    edit([...draft, { menuId: menu.id, quantity: '' }]);
                    setChoice('');
                  }
                }}
              >
                Add item
              </button>
            </div>
          )}
          {draft.map((item) => {
            const menu = menus?.find((menu) => menu.id === item.menuId);
            return (
              <div className="shortage-plan-row" key={item.menuId}>
                <div>
                  <strong className="live-ingredient-name">
                    {menu
                      ? menu.name.trim()
                        ? menu.name
                        : 'Name not recorded'
                      : menus
                        ? 'Menu item unavailable'
                        : 'Menu item'}
                  </strong>
                  <small className="muted">
                    Menu #{item.menuId}
                    {menu && ` · ${menu.is_active ? 'Active' : 'Inactive'}`}
                  </small>
                </div>
                <label>
                  Whole quantity
                  <input
                    aria-label={`Whole quantity for menu ${item.menuId}`}
                    inputMode="numeric"
                    type="text"
                    autoComplete="off"
                    value={item.quantity}
                    onChange={(e) =>
                      edit(
                        draft.map((row) =>
                          row.menuId === item.menuId
                            ? { ...row, quantity: e.target.value }
                            : row,
                        ),
                      )
                    }
                  />
                </label>
                <button
                  type="button"
                  className="button small"
                  aria-label={`Remove menu ${item.menuId}`}
                  onClick={() =>
                    edit(draft.filter((row) => row.menuId !== item.menuId))
                  }
                >
                  Remove
                </button>
              </div>
            );
          })}
          <p className="connection-note">
            {draft.length} / 100 items. Inactive items stay visible; this
            calculation does not authorize a sale. Editing the plan clears the
            previous result.
          </p>
          <button
            className="button primary"
            type="submit"
            disabled={!menus || menus.length === 0}
          >
            Preview shortages
          </button>
          {inputError && (
            <p role="alert" className="info-box">
              {inputError}
            </p>
          )}
        </form>
      </Panel>
      {submitted && menus && (
        <PreviewResult restaurant={restaurant} plan={submitted} menus={menus} />
      )}
    </>
  );
}

export default function LiveShortagePage() {
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  const selected = data?.find((r) => r.id === restaurant?.id) ?? null;
  return (
    <>
      <PageHeading
        eyebrow="MANUAL WHAT-IF PLAN"
        title="Planned-demand shortage preview"
        description="Compare an explicit menu plan with current recipes and saved stock. This is not a forecast or a stock reservation."
        action={<Badge tone="neutral">Read-only</Badge>}
      />
      <Panel
        title="Restaurant"
        action={
          <button className="button small" onClick={retry} disabled={loading}>
            <RefreshCw size={14} />
            Refresh restaurants
          </button>
        }
      >
        <ResourceState
          {...{ loading, error, retry }}
          empty={data?.length === 0}
          emptyTitle="No restaurants yet"
          emptyDescription="Choose a configured backend with restaurant records to begin."
        />
        {data && data.length > 0 && (
          <div className="table-toolbar filter-controls">
            <label className="live-restaurant-picker">
              Restaurant
              <select
                aria-label="Restaurant"
                value={selected?.id ?? ''}
                onChange={(e) =>
                  selectRestaurant(
                    data.find((r) => String(r.id) === e.target.value) ?? null,
                  )
                }
              >
                <option value="">Choose a restaurant</option>
                {data.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} (#{r.id})
                  </option>
                ))}
              </select>
            </label>
            <span className="muted">
              {selected && `${selected.currency} · ${selected.timezone}`}
            </span>
          </div>
        )}
        {data && restaurant && !selected && (
          <p className="info-box">
            The previous restaurant is no longer in the returned list. Choose
            another restaurant.
          </p>
        )}
      </Panel>
      {selected && <PlanForm key={selected.id} restaurant={selected} />}
      <p className="connection-note">
        Uses current recipes and saved stock. Unknown stock is not zero. This
        preview does not deduct stock, reserve ingredients or place purchases.{' '}
        <Link className="text-link" to="/inventory/live">
          View saved inventory
        </Link>{' '}
        or{' '}
        <Link className="text-link" to="/dashboard/live">
          view completed sales
        </Link>
        .
      </p>
    </>
  );
}
