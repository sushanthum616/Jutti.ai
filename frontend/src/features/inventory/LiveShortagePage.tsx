import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';
import { BriefingSlab, ICONS, SlabHighlight } from '../../jutti/app';
import { useResource } from '../../hooks/useResource';
import type { Restaurant } from '../connection/api';
import { InventoryHeader } from './InventoryHeader';
import { EmptyCard, ErrorCard, LoadingCard } from './InventoryStates';
import { RestaurantGate } from './RestaurantScope';
import { ShortagePlanPanel, type DraftItem } from './ShortagePlanPanel';
import { ShortagePreviewPanel } from './ShortagePreviewPanel';
import {
  getMenuItems,
  previewShortages,
  shortagePlanSchema,
  type MenuItem,
  type ShortagePlan,
} from './shortageApi';
import { useRestaurantScope } from './useRestaurantScope';
import { getForecast } from '../forecast/api';
import { shortDay, weekDay } from '../forecast/forecastModel';
import { forecastPlanFor, type ForecastPlan } from './forecastPlan';
import './inventory-common.css';
import './shortages.css';

const PLAN_ERROR =
  'Choose 1–100 distinct menu items from this restaurant and enter whole quantities from 1 to 2147483647. Remove unavailable items before trying again.';

/** Menu choices for the restaurant; re-read on refresh while the previous list stays. */
function useMenus(restaurantId: number, refreshKey: number) {
  const loader = useCallback(
    (signal: AbortSignal) => getMenuItems(restaurantId, signal),
    // refreshKey re-reads the menu when the header refresh is pressed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [restaurantId, refreshKey],
  );
  const { data, loading, error, retry } = useResource(loader);
  const [kept, setKept] = useState<MenuItem[] | null>(null);
  if (data && data !== kept) setKept(data);
  if (error && kept) setKept(null);
  return {
    menus: data ?? (loading ? kept : null),
    fresh: data,
    loading,
    error,
    retry,
  };
}

function PlanArea({
  restaurant,
  refreshKey,
  onRefresh,
}: {
  restaurant: Restaurant;
  refreshKey: number;
  onRefresh: () => void;
}) {
  const { menus, fresh, loading, error } = useMenus(restaurant.id, refreshKey);
  const [draft, setDraft] = useState<DraftItem[]>([]);
  // Submitted plan + input error are tied to the refresh they were made in: a refresh of
  // the menu choices clears the previous result but keeps the draft (old page behaviour).
  const [submitted, setSubmitted] = useState<{
    plan: ShortagePlan;
    key: number;
  } | null>(null);
  const [inputError, setInputError] = useState<{
    text: string;
    key: number;
  } | null>(null);
  const [stale, setStale] = useState(false);
  // Set while the plan is exactly the forecast plan; any manual edit clears it.
  const [fromForecast, setFromForecast] = useState<ForecastPlan | null>(null);
  const [forecastMsg, setForecastMsg] = useState<string | null>(null);
  const [forecastLoading, setForecastLoading] = useState(false);
  const plan =
    submitted && submitted.key === refreshKey ? submitted.plan : null;

  const previewLoader = useCallback(
    (signal: AbortSignal) =>
      plan
        ? previewShortages(restaurant.id, plan, signal)
        : Promise.resolve(null),
    [restaurant.id, plan],
  );
  const preview = useResource(previewLoader);

  const edit = (items: DraftItem[]) => {
    setDraft(items);
    if (plan) setStale(true);
    setSubmitted(null);
    setInputError(null);
  };
  const manualEdit = (items: DraftItem[]) => {
    setFromForecast(null);
    setForecastMsg(null);
    edit(items);
  };
  const submit = () => submitItems(draft);
  const submitItems = (items: DraftItem[]) => {
    const parsed = shortagePlanSchema.safeParse({
      items: items.map((item) => ({
        menu_item_id: item.menuId,
        quantity: /^\d+$/.test(item.quantity) ? Number(item.quantity) : NaN,
      })),
    });
    if (
      !parsed.success ||
      !fresh ||
      items.some((item) => !fresh.some((menu) => menu.id === item.menuId))
    ) {
      setSubmitted(null);
      setInputError({ text: PLAN_ERROR, key: refreshKey });
      return;
    }
    setInputError(null);
    setStale(false);
    setSubmitted({ plan: parsed.data, key: refreshKey });
  };
  const fillFromForecast = async () => {
    if (!fresh) return;
    setForecastLoading(true);
    setForecastMsg(null);
    try {
      const result = forecastPlanFor(
        await getForecast(),
        restaurant.name,
        fresh,
      );
      if (!result.ok) {
        setForecastMsg(result.reason);
        return;
      }
      const { plan: next } = result;
      edit(next.draft);
      setFromForecast(next);
      submitItems(next.draft);
      if (next.missing.length)
        setForecastMsg(
          `Left out ${next.missing.length} forecast dish${next.missing.length === 1 ? '' : 'es'} this saved menu doesn’t have: ${next.missing.join(', ')}.`,
        );
    } catch (err) {
      setForecastMsg(
        err instanceof Error ? err.message : 'The forecast couldn’t be loaded.',
      );
    } finally {
      setForecastLoading(false);
    }
  };

  const name = restaurant.name.trim() || `Restaurant #${restaurant.id}`;
  if (!menus && loading)
    return (
      <LoadingCard message={`Loading menu choices for ${name}…`}>
        <div className="jt-sh-grid" aria-hidden="true">
          <div
            style={{
              flex: '1 1 300px',
              display: 'flex',
              flexDirection: 'column',
              gap: 10,
            }}
          >
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="jt-inv-skel-kpi"
                style={{ height: 58, borderRadius: 18 }}
              />
            ))}
          </div>
        </div>
      </LoadingCard>
    );
  if (error)
    return (
      <ErrorCard
        chip="Couldn't load menu choices"
        title="We couldn’t load this view"
        message="The saved menu items didn’t come through, so there’s nothing to plan yet. Nothing was changed."
        detail={error}
        retry={onRefresh}
        extra={
          <Link to="/inventory/live" className="jt-inv-btn jt-inv-btn--glass">
            View saved inventory
          </Link>
        }
      />
    );
  if (!menus) return null;

  const short =
    preview.data?.ingredients.filter((r) => r.status === 'shortage').length ??
    0;
  const hero =
    plan && preview.data
      ? short
        ? [
            `${short} ${short === 1 ? 'ingredient runs' : 'ingredients run'} short`,
            fromForecast
              ? `by ${weekDay(fromForecast.last)}.`
              : 'for this plan.',
          ]
        : fromForecast
          ? [
              'Saved stock covers',
              `the forecast through ${weekDay(fromForecast.last)}.`,
            ]
          : ['Saved stock covers', 'this whole plan.']
      : ['Plan a service.', 'See what runs short.'];
  const previewOff = !fresh || fresh.length === 0;

  return (
    <>
      {menus.length === 0 ? (
        <EmptyCard
          icon={ICONS.menu}
          title="No menu items yet"
          label="No menu items"
          actions={
            <>
              <Link to="/connection" className="jt-inv-btn jt-inv-btn--gloss">
                Sync POS menu
              </Link>
              <button
                type="button"
                className="jt-inv-btn jt-inv-btn--glass"
                onClick={onRefresh}
              >
                Refresh menu choices
              </button>
            </>
          }
        >
          {name} has no saved menu items, so there’s nothing to plan. Ask your
          backend teammate to provide menu items and complete recipes, then come
          back.
        </EmptyCard>
      ) : (
        <BriefingSlab
          className="jt-inv-slab"
          ariaLabel="Shortage summary"
          eyebrow={
            fromForecast
              ? `Shortage check · ${name} · forecast plan ${shortDay(fromForecast.first)} – ${shortDay(fromForecast.last)}`
              : `Shortage check · ${name} · undated what-if plan`
          }
          title={
            <>
              {hero[0]} <SlabHighlight>{hero[1]}</SlabHighlight>
            </>
          }
          body={
            fromForecast
              ? `The plan is the research forecast for ${shortDay(fromForecast.first)} – ${weekDay(fromForecast.last)}, made from sales up to ${weekDay(fromForecast.origin)} and rounded up to whole portions. We multiply by today’s recipes and compare with saved stock, assuming no deliveries. Only the forecast dishes are counted, and nothing is reserved or ordered.`
              : 'Plan how many of each dish you’ll sell. We multiply by today’s recipes and compare with saved stock. This is not a forecast and it doesn’t reserve or order anything.'
          }
          actions={
            <>
              <button
                type="button"
                className="jt-inv-slab-white"
                onClick={submit}
                disabled={previewOff}
              >
                Preview shortages
              </button>
              <button
                type="button"
                className="jt-frost-btn"
                onClick={() => void fillFromForecast()}
                disabled={previewOff || forecastLoading}
              >
                {forecastLoading ? 'Loading forecast…' : 'Fill from forecast'}
              </button>
              <Link to="/forecast" className="jt-frost-btn">
                Open forecasts
              </Link>
            </>
          }
        />
      )}
      {forecastMsg ? (
        <p role="status" className="jt-inv-note">
          {forecastMsg}
        </p>
      ) : null}
      {menus.length > 0 || draft.length > 0 ? (
        <div className="jt-sh-grid">
          <ShortagePlanPanel
            draft={draft}
            menus={menus}
            currency={restaurant.currency}
            edit={manualEdit}
            inputError={
              inputError && inputError.key === refreshKey
                ? inputError.text
                : null
            }
            onSubmit={submit}
            previewDisabled={previewOff}
          />
          <ShortagePreviewPanel
            preview={{
              plan,
              stale,
              data: preview.data,
              loading: preview.loading,
              error: preview.error,
              retry: preview.retry,
            }}
            menus={menus}
            timeZone={restaurant.timezone}
          />
        </div>
      ) : null}
    </>
  );
}

/** /inventory/shortages: manual what-if menu plan vs current recipes and saved stock. */
export default function LiveShortagePage() {
  const scope = useRestaurantScope();
  const [refreshKey, setRefreshKey] = useState(0);
  const refresh = () => {
    scope.retry();
    setRefreshKey((k) => k + 1);
  };
  const selected = scope.selected;
  return (
    <>
      <InventoryHeader
        title="Shortages"
        scope={scope}
        sync={
          selected
            ? `Current recipes + saved stock · ${selected.currency} · ${selected.timezone}`
            : 'Current recipes + saved stock'
        }
        syncState={scope.error ? 'error' : scope.loading ? 'loading' : 'ready'}
        refreshLabel="Refresh restaurants and menu choices"
        onRefresh={refresh}
        rightAction={
          <Link to="/inventory/live" className="jt-inv-headlink">
            Saved inventory
          </Link>
        }
        phoneTrailing={
          <Link to="/inventory/live" className="jt-pill">
            View inventory
          </Link>
        }
      />
      {selected ? (
        <PlanArea
          key={selected.id}
          restaurant={selected}
          refreshKey={refreshKey}
          onRefresh={refresh}
        />
      ) : (
        <RestaurantGate
          scope={scope}
          emptyCopy="Choose a configured backend with restaurant records to begin."
          chooseCopy="Choose a restaurant to plan a service against its current recipes and saved stock."
        />
      )}
      <p className="jt-inv-note">
        Uses current recipes and saved stock. Unknown stock is not zero. This
        preview doesn’t deduct stock, reserve ingredients or place purchases.{' '}
        <Link to="/inventory/live">View saved inventory</Link> or{' '}
        <Link to="/dashboard/live">view completed sales</Link>.
      </p>
    </>
  );
}
