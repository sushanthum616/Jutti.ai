/**
 * The app's page map: one list drives the desktop sidebar, the phone "More" sheet and
 * the phone tab bar, so labels, icons and routes can never drift apart.
 * Icons are the design's SVG path data (DaylightGlass `I` map, 24x24, stroked).
 */

export type PageKey =
  | 'home'
  | 'assistant'
  | 'inventory'
  | 'shortages'
  | 'usage'
  | 'orders'
  | 'forecasts'
  | 'menu'
  | 'pnl'
  | 'reports'
  | 'connections';

export interface AppPage {
  key: PageKey;
  label: string;
  /** Where the nav item links to. */
  to: string;
  /** SVG path data, 24x24 viewBox, stroked. */
  icon: string;
  /** Other routes that belong to this section (demo routes) and highlight it. */
  alsoActiveOn?: ReadonlyArray<string>;
}

export const ICONS = {
  home: 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z',
  chat: 'M4 5h16v11H9l-5 4z',
  box: 'M3 7l9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10',
  bell: 'M6 16V11a6 6 0 1 1 12 0v5l2 2H4zM10 21h4',
  pct: 'M5 19L19 5M7 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM17 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
  cart: 'M3 4h2l2.4 11h11l2-8H6.2M9 20a1 1 0 1 0 0-.01M18 20a1 1 0 1 0 0-.01',
  clock: 'M12 7v5l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z',
  menu: 'M4 6h16M4 12h16M4 18h10',
  pnl: 'M6 3h9l4 4v14H6zM9 12h7M9 16h7',
  trend: 'M3 17l6-6 4 4 8-8',
  plug: 'M9 3v5M15 3v5M7 8h10v4a5 5 0 0 1-10 0zM12 17v4',
  dashboard: 'M4 13h6V4H4zM14 20h6v-9h-6zM14 4v4h6V4zM4 20h6v-4H4z',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  close: 'M6 6l12 12M18 6L6 18',
  chevronRight: 'M9 6l6 6-6 6',
  chevronLeft: 'M15 6l-6 6 6 6',
  chevronDown: 'M6 9l6 6 6-6',
  calendar: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4',
  logo: 'M14 4v10.5a4.5 4.5 0 0 1-9 0M19 17.6a.6.6 0 1 0 0 1.2a.6.6 0 1 0 0-1.2',
} as const;

export const APP_PAGES: ReadonlyArray<AppPage> = [
  {
    key: 'home',
    label: 'Home',
    to: '/dashboard/live',
    icon: ICONS.home,
    alsoActiveOn: ['/dashboard/demo'],
  },
  {
    key: 'assistant',
    label: 'Ask JUTTI.AI',
    to: '/assistant',
    icon: ICONS.chat,
  },
  {
    key: 'inventory',
    label: 'Inventory',
    to: '/inventory/live',
    icon: ICONS.box,
    alsoActiveOn: ['/inventory'],
  },
  {
    key: 'shortages',
    label: 'Shortages',
    to: '/inventory/shortages',
    icon: ICONS.bell,
  },
  {
    key: 'usage',
    label: 'Usage',
    to: '/inventory/consumption',
    icon: ICONS.pct,
  },
  {
    key: 'orders',
    label: 'Orders',
    to: '/orders/live',
    icon: ICONS.cart,
    alsoActiveOn: ['/orders'],
  },
  { key: 'forecasts', label: 'Forecasts', to: '/forecast', icon: ICONS.clock },
  { key: 'menu', label: 'Menu performance', to: '/menu', icon: ICONS.menu },
  { key: 'pnl', label: 'Profit & loss', to: '/finance', icon: ICONS.pnl },
  {
    key: 'reports',
    label: 'Reports',
    to: '/inventory/reports',
    icon: ICONS.trend,
  },
  {
    key: 'connections',
    label: 'Connections',
    to: '/connection',
    icon: ICONS.plug,
  },
];

export const ACCOUNT_PATH = '/account';

/** Strip a trailing slash so "/inventory/" matches "/inventory". */
function normalise(pathname: string): string {
  return pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
}

/** The page whose section the current route belongs to, or null (404, /account…). */
export function activePageKey(pathname: string): PageKey | null {
  const path = normalise(pathname);
  const page = APP_PAGES.find(
    (p) => p.to === path || (p.alsoActiveOn ?? []).includes(path),
  );
  return page ? page.key : null;
}

export type PhoneTab = 'chat' | 'dashboard' | 'alerts' | 'more';

/** Which phone tab lights up for a route: everything without its own tab is "More". */
export function activePhoneTab(pathname: string): PhoneTab {
  const key = activePageKey(pathname);
  if (key === 'assistant') return 'chat';
  if (key === 'home') return 'dashboard';
  if (key === 'shortages') return 'alerts';
  return 'more';
}
