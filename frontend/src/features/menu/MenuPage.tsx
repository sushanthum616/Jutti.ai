import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { SyncChip } from '../../jutti';
import {
  BriefingSlab,
  Icon,
  ICONS,
  KpiGrid,
  KpiTile,
  NotificationBell,
  PageHeader,
  PhoneHeader,
  PhoneHeaderButton,
  Sheet,
  SheetModule,
  SlabHighlight,
} from '../../jutti/app';
import { isDemo } from '../../services/apiClient';
import { useResource } from '../../hooks/useResource';
import { exportCsv } from '../../utils/format';
import { getMenu } from './api';
import {
  PageEmpty,
  PageError,
  PageLoading,
  PageToast,
} from '../finance/PageKit';
import { MenuScatter } from './MenuScatter';
import { MenuDishes } from './MenuDishes';
import {
  ALL_DISHES,
  LOW_MARGIN,
  STATUS,
  filterDishes,
  int,
  menuTotals,
  money,
  money2,
  pct,
  toDish,
  type Dish,
  type Filters,
  type Group,
} from './menuModel';
import { useFlash } from '../finance/useFlash';
import '../finance/page-kit.css';
import './menu.css';

const DOWNLOAD = 'M12 4v11M7 10l5 5 5-5M5 20h14';
const CSV_NAME = 'jutti-menu.csv';
const SOURCE = isDemo ? 'Sample' : 'API';
const NUMBER_WORDS = ['No', 'One', 'Two', 'Three', 'Four', 'Five', 'Six'];
const INITIAL: Filters = {
  category: ALL_DISHES,
  group: 'All',
  query: '',
  sort: 'sold',
};

function exportMenu(rows: ReadonlyArray<Dish>) {
  exportCsv(
    CSV_NAME,
    [
      'Dish',
      'Category',
      'Price USD',
      'Food cost USD',
      'Contribution USD',
      'Margin percent',
      'Sold',
    ],
    rows.map((i) => [
      i.name,
      i.category,
      i.price,
      i.food,
      i.contribution,
      i.margin,
      i.sold,
    ]),
  );
}

/** Black briefing slab: headline from the data + the thinnest-margin dish module. */
function MenuSlab({
  dishes,
  onOpen,
}: {
  dishes: ReadonlyArray<Dish>;
  onOpen: (id: number) => void;
}) {
  const stars = dishes.filter((d) => d.status === 'Star').length;
  const thin = dishes.reduce(
    (a, d) => (d.margin < a.margin ? d : a),
    dishes[0],
  );
  return (
    <BriefingSlab
      ariaLabel="Menu briefing"
      className="jt-mn-slab"
      eyebrow={`Menu performance · ${dishes.length} dishes`}
      title={
        <>
          {NUMBER_WORDS[stars] ?? String(stars)}{' '}
          {stars === 1 ? 'star carries' : 'stars carry'} the menu. {thin.name}{' '}
          has the <SlabHighlight>thinnest margin.</SlabHighlight>
        </>
      }
      body="Contribution is price minus ingredient cost, before labor and overhead. Click any dish for its recipe cost."
      actions={
        <div className="jt-pk-slab-module">
          <div className="jt-pk-slab-module__top">
            <span className="jt-pk-slab-module__eyebrow">Thinnest margin</span>
            <span
              className={`jt-pk-pill jt-pk-pill--${thin.margin < LOW_MARGIN ? 'bad' : 'good'}`}
            >
              {pct(thin.margin)}
            </span>
          </div>
          <span className="jt-pk-slab-module__title">
            {thin.name} at {money2(thin.price)}
          </span>
          <span className="jt-pk-slab-module__body">
            Ingredient cost {money2(thin.food)} leaves{' '}
            {money2(thin.contribution)} per dish across {int(thin.sold)} orders.
          </span>
          <div className="jt-pk-row">
            <span className="jt-pk-chip jt-pk-chip--dark">
              {isDemo ? 'Sample menu' : 'Menu items · API'}
            </span>
          </div>
          <div className="jt-pk-row jt-pk-row--8">
            <button
              type="button"
              className="jt-pk-btn jt-pk-btn--white"
              onClick={() => onOpen(thin.id)}
            >
              Open details
            </button>
          </div>
        </div>
      }
    />
  );
}

function MenuKpis({ dishes }: { dishes: ReadonlyArray<Dish> }) {
  const t = menuTotals(dishes);
  const tiles = [
    {
      label: 'Dishes sold',
      value: int(t.sold),
      note: `Across ${dishes.length} dishes`,
    },
    { label: 'Menu revenue', value: money(t.revenue), note: 'Price × orders' },
    {
      label: 'Avg contribution',
      value: money2(t.avgContribution),
      note: 'Per dish sold',
    },
    {
      label: 'Avg margin',
      value: pct(t.avgMargin),
      note: 'Weighted by orders',
    },
  ];
  return (
    <KpiGrid>
      {tiles.map((k, i) => (
        <KpiTile
          key={k.label}
          label={k.label}
          value={k.value}
          note={k.note}
          source={SOURCE}
          delay={0.35 + i * 0.06}
        />
      ))}
    </KpiGrid>
  );
}

const GROUPS: ReadonlyArray<{
  id: Group;
  label: string;
  hint: string;
  fill: string;
}> = [
  {
    id: 'All',
    label: 'All dishes',
    hint: 'Everything on the menu.',
    fill: 'rgba(17,17,20,.12)',
  },
  {
    id: 'Star',
    label: 'Stars',
    hint: STATUS.Star.hint,
    fill: STATUS.Star.fill,
  },
  {
    id: 'Popular',
    label: 'Popular',
    hint: STATUS.Popular.hint,
    fill: STATUS.Popular.fill,
  },
  {
    id: 'Opportunity',
    label: 'Opportunity',
    hint: STATUS.Opportunity.hint,
    fill: STATUS.Opportunity.fill,
  },
];

function GroupFilter({
  dishes,
  group,
  onPick,
}: {
  dishes: ReadonlyArray<Dish>;
  group: Group;
  onPick: (g: Group) => void;
}) {
  const count = (g: Group) =>
    g === 'All' ? dishes.length : dishes.filter((d) => d.status === g).length;
  return (
    <div className="jt-mn-groups" role="group" aria-label="Filter by group">
      <span className="jt-mn-eyebrow" aria-hidden="true">
        Filter by group
      </span>
      {GROUPS.map((g) => (
        <button
          key={g.id}
          type="button"
          aria-pressed={g.id === group}
          className="jt-mn-group"
          onClick={() => onPick(g.id)}
        >
          <span className="jt-mn-swatch" style={{ background: g.fill }} />
          <span className="jt-mn-group__text">
            <span className="jt-mn-group__label">{g.label}</span>
            <span className="jt-mn-group__hint">{g.hint}</span>
          </span>
          <span className="jt-mn-group__count">{count(g.id)}</span>
        </button>
      ))}
    </div>
  );
}

/** Dish detail: dark Control Center sheet (bottom sheet on phone). */
function DishSheet({
  dish,
  onClose,
}: {
  dish: Dish | undefined;
  onClose: () => void;
}) {
  if (!dish) return null;
  const facts = [
    ['Selling price', money2(dish.price)],
    ['Ingredient cost per dish', money2(dish.food)],
    ['Contribution per dish', money2(dish.contribution)],
    ['Contribution margin', pct(dish.margin)],
    ['Revenue', money(dish.revenue)],
  ];
  return (
    <Sheet
      open
      onClose={onClose}
      title={dish.name}
      subtitle={`${dish.category} · ${dish.status} · ${dish.sold} orders`}
      width={560}
      className="jt-mn-sheet"
      footer={
        <>
          <button type="button" className="jt-mn-sheet__btn" onClick={onClose}>
            Close
          </button>
          <Link to="/assistant" className="jt-mn-sheet__ask">
            Ask JUTTI.AI about this dish
          </Link>
        </>
      }
    >
      <SheetModule className="jt-mn-facts">
        <dl>
          {facts.map(([label, value]) => (
            <div key={label} className="jt-mn-fact">
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </SheetModule>
      <SheetModule className="jt-mn-recipe">
        <h3>Recipe ingredients</h3>
        <ul>
          {dish.ingredients.map((s) => {
            const [name, qty] = s.split(' · ');
            return (
              <li key={s}>
                <span>{name}</span>
                {qty ? <span className="jt-mn-recipe__qty">{qty}</span> : null}
              </li>
            );
          })}
        </ul>
        <span className="jt-mn-recipe__note">
          Recipe quantities and costs come from your recipes.
          {isDemo ? ' Sample values shown.' : ''}
        </span>
      </SheetModule>
    </Sheet>
  );
}

export default function MenuPage() {
  const { data, loading, error, retry } = useResource(getMenu);
  const [params, setParams] = useSearchParams();
  const [filters, setFilters] = useState<Filters>(INITIAL);
  const [toast, flash] = useFlash();
  const dishes = useMemo(() => (data ?? []).map(toDish), [data]);
  const rows = filterDishes(dishes, filters);
  const selectedId = Number(params.get('item')) || null;
  const selected = dishes.find((d) => d.id === selectedId);
  const open = (id: number) => setParams({ item: String(id) });
  const ready = !!data && dishes.length > 0;
  const doExport = () => {
    if (!ready) return;
    exportMenu(rows);
    flash(`Downloaded ${CSV_NAME}`);
  };
  const update = (next: Partial<Filters>) =>
    setFilters((f) => ({ ...f, ...next }));

  return (
    <>
      <PageHeader
        left={
          <SyncChip>
            {isDemo ? 'Demo data · sample menu' : 'Menu items from your API'}
          </SyncChip>
        }
        right={
          <>
            <NotificationBell />
            <button
              type="button"
              className="jt-pk-btn jt-pk-btn--gloss jt-pk-btn--header"
              disabled={!ready}
              onClick={doExport}
            >
              <Icon d={DOWNLOAD} size={15} strokeWidth={2} />
              Export menu
            </button>
          </>
        }
      />
      <PhoneHeader
        title="Menu performance"
        actions={
          <>
            <PhoneHeaderButton
              label="Export menu"
              disabled={!ready}
              onClick={doExport}
            >
              <Icon d={DOWNLOAD} size={18} strokeWidth={1.9} />
            </PhoneHeaderButton>
            <NotificationBell variant="phone" />
          </>
        }
      />
      {loading ? (
        <PageLoading
          title="Menu performance"
          text="Reading sales mix and recipe costs…"
        />
      ) : null}
      {error ? (
        <PageError
          title="We couldn’t load your menu"
          body="The menu service didn’t return your dishes. Nothing is lost. Try again, or check that your sources are still connected."
          detail={error}
          onRetry={retry}
        />
      ) : null}
      {data && dishes.length === 0 ? (
        <PageEmpty
          title="No menu items yet"
          body="Connect your POS and JUTTI.AI will pull every dish, its sales and its recipe cost here."
          ctaLabel="Connect your POS"
          icon={ICONS.menu}
        />
      ) : null}
      {ready ? (
        <>
          <MenuSlab dishes={dishes} onOpen={open} />
          <MenuKpis dishes={dishes} />
          <section
            className="jt-panel mg jt-mn-engine"
            aria-label="Menu engineering"
          >
            <MenuScatter
              dishes={dishes}
              selectedId={selectedId}
              onOpen={open}
            />
            <GroupFilter
              dishes={dishes}
              group={filters.group}
              onPick={(group) => update({ group })}
            />
          </section>
          <MenuDishes
            dishes={dishes}
            rows={rows}
            filters={filters}
            onFilters={update}
            onClear={() => setFilters({ ...INITIAL, sort: filters.sort })}
            onOpen={open}
          />
        </>
      ) : null}
      <DishSheet dish={selected} onClose={() => setParams({})} />
      <PageToast message={toast} />
    </>
  );
}
