import type { NavRailItem } from '../components/NavRail';

/** Icon paths verbatim from DaylightGlass.dc.html (`I`, `cart`, `plug`). */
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
  chevronLeft: 'M15 6l-6 6 6 6',
  chevronRight: 'M9 6l6 6-6 6',
  plus: 'M12 5v14M5 12h14',
  send: 'M12 19V5M5 12l7-7 7 7',
} as const;

export const NAV_ITEMS: ReadonlyArray<NavRailItem> = [
  { label: 'Home', href: '#home', icon: ICONS.home, active: true },
  { label: 'Ask JUTTI.AI', href: '#ask', icon: ICONS.chat },
  { label: 'Inventory', href: '#inventory', icon: ICONS.box },
  { label: 'Shortages', href: '#shortages', icon: ICONS.bell, badge: 3 },
  { label: 'Usage', href: '#usage', icon: ICONS.pct },
  { label: 'Orders', href: '#orders', icon: ICONS.cart },
  { label: 'Forecasts', href: '#forecasts', icon: ICONS.clock },
  { label: 'Menu performance', href: '#menu', icon: ICONS.menu },
  { label: 'Profit & loss', href: '#pnl', icon: ICONS.pnl },
  { label: 'Reports', href: '#reports', icon: ICONS.trend },
  { label: 'Connections', href: '#connections', icon: ICONS.plug },
];
