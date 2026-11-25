# jutti/app: shell + shared page building blocks

Import everything from `src/jutti/app` (and primitives such as `Button`, `IconButton`,
`SegmentedControl`, `SyncChip`, `StatusChip`, `SourceChip`, `ThinkingDots`, `Toast`,
`GlassPanel` from `src/jutti`).

## The page contract

The app `Shell` renders `.jt-root > .jt-page > [sidebar] [.jt-main > <Outlet/>]` plus the
phone `PhoneTabBar`. **Your page renders its own headers and content** as siblings inside
`.jt-main` (a flex column with an 18px gap, 12px on phone). Do not add another `.jt-root`
or page padding.

```tsx
export default function InventoryPage() {
  return (
    <>
      <PageHeader
        left={<><SegmentedControl … /><SyncChip>Balances read 2 min ago</SyncChip></>}
        right={<><NotificationBell /><Button>Export CSV</Button></>}
      />
      <PhoneHeader
        title="Inventory"
        actions={<><PhoneHeaderButton label="Export CSV" onClick={…}><Icon d={…} /></PhoneHeaderButton><NotificationBell variant="phone" /></>}
      />
      <PillRow label="Restaurant" className="jt-only-phone">
        {locs.map((l) => <Pill key={l.id} pressed={l.id === sel} onClick={…}>{l.name}</Pill>)}
      </PillRow>
      <KpiGrid>…</KpiGrid>
      <Panel title="Ingredients" actions={<span>42 items</span>}>…</Panel>
    </>
  );
}
```

Responsive helpers (layout.css): `jt-only-desk` (hidden ≤600px), `jt-only-phone` (shown
only ≤600px, as `display:flex`). Phone inputs inside `.jt-page` get 16px font automatically.

## Components

| Component                    | Props                                                                                        | Notes                                                                                                                                                                                                                                              |
| ---------------------------- | -------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `PageHeader`                 | `left?, right?, className?`                                                                  | Desktop frosted bar (radius 20). `right` is pushed to the end. Hidden on phone.                                                                                                                                                                    |
| `PhoneHeader`                | `title, actions?, className?`                                                                | J. tile + title + round actions. Hidden on desktop.                                                                                                                                                                                                |
| `PhoneHeaderButton`          | `label` (aria), `dot?`, button props                                                         | 44px round glass (`roundGlass`).                                                                                                                                                                                                                   |
| `PillRow`                    | `label` (group name), `children`                                                             | Edge-to-edge horizontal scroll. Add `className="jt-only-phone"` for phone only.                                                                                                                                                                    |
| `Pill`                       | `pressed?`, button props                                                                     | Gloss black when pressed, white glass otherwise. `aria-pressed` set for you.                                                                                                                                                                       |
| `NotificationBell`           | `items?`, `variant?: 'desk' \| 'phone'`                                                      | Desktop popover / phone dark sheet. Default items: demo samples in demo mode, empty ("not available from the current backend") in api mode.                                                                                                        |
| `Panel`                      | `title?, actions?, ariaLabel?, as?, headingLevel?, delay?`                                   | Frosted card (`CARD`), radius 34, padding 20, gap 12, h2 22px.                                                                                                                                                                                     |
| `KpiGrid`                    | `ariaLabel? = 'Key numbers'`                                                                 | auto-fit `minmax(160px,1fr)`, gap 14; odd last tile spans on phone.                                                                                                                                                                                |
| `KpiTile`                    | `label, value, source?, delta?, tone?: 'good'\|'bad'\|'warn'\|'info', spark?, note?, delay?` | `spark` = path on a 72×22 viewBox.                                                                                                                                                                                                                 |
| `BriefingSlab`               | `ariaLabel, title, body?, eyebrow?, controls?, actions?, headingLevel? = 1, sheen? = true`   | Glossy black slab. Use `<SlabHighlight>` for the gold words, `<Button variant="white" size="lg">` + `<SlabButton>` (frosted) for actions. A `<Link>` placed directly in `actions` gets the white pill style.                                       |
| `RecommendationCard`         | `eyebrow, title, impact?, children?, sources?, primary?, secondary?, dismiss?`               | Actions are `{ label, onClick, disabled? }`. Primary = gloss, secondary = white, dismiss = text.                                                                                                                                                   |
| `Sheet`                      | `open, onClose, title, subtitle?, tone? = 'dark', width? = 480, footer?, phoneOnly?`         | Centered Control Center dialog on desktop, bottom sheet with grabber on phone. Esc / scrim close, focus goes to Close, Tab trapped, focus returns to the opener. Portals into its own `.jt-root`. Use `<SheetModule>` for the lighter inner tiles. |
| `DateRangePicker`            | `value: DateRangeValue, onChange, title?, dialogLabel?, applyLabel?, today?`                 | `{ start: 'YYYY-MM-DD', end, compare: 'prev'\|'year'\|'none' }`. Start from `defaultRange(new Date())` ("This week"). Draft vs applied: `onChange` fires only on "Show sales". Phone = bottom sheet.                                               |
| `useDateRangePicker`         | same options                                                                                 | The headless state if you need a custom trigger.                                                                                                                                                                                                   |
| `PhoneTabBar`                | `active?, alertBadge? = 3, org?`                                                             | Rendered by the Shell. Pages outside the Shell (chat) can render it themselves.                                                                                                                                                                    |
| `MoreSheet`                  | `open, onClose, badges?, org?`                                                               | "All pages" sheet; current route = white pill.                                                                                                                                                                                                     |
| `StackedList` / `StackedRow` | `label` / children                                                                           | Phone half of "table on desktop / rows on phone".                                                                                                                                                                                                  |
| `Icon`                       | `d, size? = 18, strokeWidth? = 1.7, color?`                                                  | Stroked design icon. Paths in `ICONS`.                                                                                                                                                                                                             |
| `RouterAnchor`               | `href` + anchor props                                                                        | `<a href>` → react-router `Link` (for `NavRail linkAs`).                                                                                                                                                                                           |
| `useIsPhone()`               | —                                                                                            | `matchMedia('(max-width: 600px)')`, false in jsdom. Prefer CSS; use this only to pick between two different widgets.                                                                                                                               |

## Table on desktop / stacked rows on phone

Render both from the same data; CSS shows one:

```tsx
<Panel title="Locations this week">
    <div className="jt-only-desk jt-table-wrap">
        <table className="jt-table">
            <thead>
                <tr>
                    <th>Location</th>
                    <th className="jt-num">Net sales</th>
                </tr>
            </thead>
            <tbody>
                {rows.map((r) => (
                    <tr key={r.id}>
                        <td>{r.name}</td>
                        <td className="jt-num">{r.sales}</td>
                    </tr>
                ))}
            </tbody>
        </table>
    </div>
    <StackedList label="Locations this week">
        {rows.map((r) => (
            <StackedRow key={r.id}>
                <strong>{r.name}</strong>
                <span>{r.sales}</span>
            </StackedRow>
        ))}
    </StackedList>
</Panel>
```

`.jt-table` / `.jt-stack__row` come from `stacked.css` (imported by `StackedRows`; import
`StackedList` or `stacked.css` yourself if you use only the table).

## Period / scope

The old shell owned a "Reporting period" select for `/dashboard/demo` and `/finance`. It now
belongs to those pages: call `usePeriod()` from `src/app/period.ts` in your header (e.g. a
`SegmentedControl` with 7d / 30d). Restaurant scope still comes from `useRestaurant()`.
