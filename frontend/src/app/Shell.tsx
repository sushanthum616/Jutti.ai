import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowUpRight,
  BarChart3,
  Bell,
  BookOpen,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  Command,
  Database,
  LayoutDashboard,
  LogIn,
  Menu,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  ShoppingBag,
  Sparkles,
  UtensilsCrossed,
  Wallet,
} from 'lucide-react';
import { Badge, Modal, SearchInput } from '../components/UI';
import type { CurrentUser } from '../features/auth/currentUserApi';
import ThemeSelect from './ThemeSelect';
import '../features/dashboard/service-desk.css';
import { isDemo, isAgentDemo } from '../services/apiClient';
import { usePeriod } from './period';
import { useRestaurant } from './restaurantContext';
const navigation = [
  { to: '/dashboard/live', label: 'Live dashboard', icon: LayoutDashboard },
  { to: '/dashboard/demo', label: 'Overview demo', icon: LayoutDashboard },
  { to: '/orders/live', label: 'Live orders', icon: ShoppingBag },
  { to: '/orders', label: 'Orders demo', icon: ShoppingBag },
  { to: '/inventory/live', label: 'Live inventory', icon: Package },
  { to: '/inventory/reports', label: 'Inventory reports', icon: Package },
  { to: '/inventory/shortages', label: 'Shortage preview', icon: BarChart3 },
  { to: '/inventory/consumption', label: 'Estimated usage', icon: BarChart3 },
  { to: '/inventory', label: 'Inventory demo', icon: Package },
  { to: '/finance', label: 'Finance', icon: Wallet },
  { to: '/forecast', label: 'Takeaway model', icon: BarChart3 },
  { to: '/menu', label: 'Menu performance', icon: UtensilsCrossed },
];
export default function Shell({
  account,
  reportsAccountMode = false,
}: {
  account?: CurrentUser | null;
  reportsAccountMode?: boolean;
}) {
  const [mobile, setMobile] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [compact, setCompact] = useState(
    () => window.matchMedia('(max-width: 1024px)').matches,
  );
  useEffect(() => {
    const media = window.matchMedia('(max-width: 1024px)');
    const update = () => {
      setCompact(media.matches);
      setMobile(false);
    };
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  const [search, setSearch] = useState(false);
  const [query, setQuery] = useState('');
  const [notifications, setNotifications] = useState(false);
  const [guide, setGuide] = useState(false);
  const location = useLocation();
  const chatView = location.pathname === '/assistant';
  const deskView =
    location.pathname.startsWith('/dashboard/') ||
    location.pathname === '/assistant';
  const { restaurant } = useRestaurant();
  const accountReports =
    reportsAccountMode && location.pathname === '/inventory/reports';
  const liveAssistant = location.pathname === '/assistant' && !isAgentDemo;
  const liveView = [
    '/orders/live',
    '/dashboard/live',
    '/inventory/live',
    '/inventory/reports',
    '/inventory/consumption',
    '/inventory/shortages',
    '/connection',
  ].includes(location.pathname);
  const takeawayView = location.pathname === '/forecast';
  const navigate = useNavigate();
  const [period, setPeriod] = usePeriod();
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setSearch((v) => !v);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);
  const active =
    navigation.find((n) => n.to === location.pathname)?.label ||
    (location.pathname === '/assistant'
      ? 'Ask RestroPilot'
      : location.pathname === '/connection'
        ? 'Backend connection'
        : 'Page not found');
  const searchItems = [
    ...navigation,
    { to: '/assistant', label: 'Ask RestroPilot', icon: Sparkles },
    { to: '/connection', label: 'Backend connection', icon: Database },
  ].filter((n) => n.label.toLowerCase().includes(query.toLowerCase()));
  const go = (to: string) => {
    navigate(to);
    setMobile(false);
    setSearch(false);
    setNotifications(false);
  };
  const sidebarContent = (
    <>
      <NavLink to="/" className="brand" onClick={() => setMobile(false)}>
        <span className="brand-icon">
          <UtensilsCrossed size={21} />
        </span>
        <span>
          restro<span className="brand-light">pilot</span>
          <span className="brand-dot">.</span>
        </span>
      </NavLink>
      <div className="workspace">
        <div className="restaurant-icon">
          <UtensilsCrossed size={18} />
        </div>
        <div>
          <strong>
            {accountReports
              ? (account?.restaurant.name ?? 'Account workspace')
              : liveAssistant
                ? 'Agent workspace'
                : takeawayView
                  ? 'Takeaway datasets'
                  : liveView
                    ? (restaurant?.name ?? 'Choose a restaurant')
                    : isDemo
                      ? 'The Olive Table'
                      : 'Restaurant workspace'}
          </strong>
          <small>
            {liveAssistant
              ? 'Server-configured restaurant'
              : takeawayView
                ? 'Historical order analysis'
                : liveView
                  ? 'Read-only backend data'
                  : isDemo
                    ? 'Demo restaurant'
                    : 'Backend integration'}
          </small>
        </div>
        <span className="workspace-dot" />
      </div>
      <button
        className="sidebar-search"
        onClick={() => {
          setMobile(false);
          setSearch(true);
        }}
      >
        <Search size={16} />
        <span>Quick search</span>
        <kbd>⌘ K</kbd>
      </button>
      <nav aria-label="Main navigation">
        {[
          {
            label: 'LIVE OPERATIONS',
            items: navigation.filter((n) =>
              [
                '/dashboard/live',
                '/orders/live',
                '/inventory/live',
                '/inventory/reports',
                '/inventory/shortages',
                '/inventory/consumption',
              ].includes(n.to),
            ),
          },
          {
            label: 'EXPLORATION & DEMOS',
            items: navigation.filter(
              (n) =>
                ![
                  '/dashboard/live',
                  '/orders/live',
                  '/inventory/live',
                  '/inventory/reports',
                  '/inventory/shortages',
                  '/inventory/consumption',
                ].includes(n.to),
            ),
          },
        ].map(({ label, items }) => (
          <div className="workspace-nav-group" key={label}>
            <p className="nav-label">{label}</p>
            {items.map((n) => (
              <NavLink
                end
                to={n.to}
                key={n.to}
                onClick={() => setMobile(false)}
                className={({ isActive }) =>
                  `nav-link ${isActive ? 'active' : ''}`
                }
              >
                <n.icon size={18} />
                <span>{n.label}</span>
                {n.to === '/inventory' && isDemo && (
                  <span className="nav-count">3</span>
                )}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <p className="nav-label intelligence-label">INTELLIGENCE</p>
      <NavLink
        to="/assistant"
        onClick={() => setMobile(false)}
        className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
      >
        <Sparkles size={18} />
        <span>Ask RestroPilot</span>
        <span className="ai-tag">AI</span>
      </NavLink>
      <div className="sidebar-bottom">
        <div className="sidebar-note">
          <span className="tiny-spark">
            <Sparkles size={16} />
          </span>
          <strong>A little clarity. A better day.</strong>
          <p>Your restaurant’s next good decision starts here.</p>
          <button onClick={() => go('/assistant')}>
            Let’s take a look <ArrowUpRight size={15} />
          </button>
        </div>
        <button
          className="nav-link"
          onClick={() => {
            setMobile(false);
            setGuide(true);
          }}
        >
          <BookOpen size={18} />
          Getting started
        </button>
        <NavLink
          to="/connection"
          onClick={() => setMobile(false)}
          className="nav-link"
        >
          <Database size={18} />
          Backend connection
        </NavLink>
        <NavLink
          to="/login"
          onClick={() => setMobile(false)}
          className="nav-link"
        >
          <LogIn size={18} />
          Sign in
        </NavLink>
        <div className="profile">
          <span className="avatar">RP</span>
          <div>
            <strong>Restaurant manager</strong>
            <small>
              {liveView
                ? 'Local workspace'
                : isDemo
                  ? 'Demo workspace'
                  : 'Local workspace'}
            </small>
          </div>
        </div>
      </div>
    </>
  );
  return (
    <div
      className={`app-shell workspace-frame ${deskView ? 'desk-shell' : ''} ${sidebarCollapsed || chatView ? 'sidebar-is-collapsed' : ''} ${chatView ? 'chat-shell' : ''}`}
    >
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      {!chatView && !compact && !sidebarCollapsed && !mobile && (
        <aside className="sidebar reference-sidebar">{sidebarContent}</aside>
      )}
      {mobile && (
        <Modal
          title="Navigation"
          className="navigation-drawer"
          onClose={() => setMobile(false)}
        >
          <div className="sidebar-mobile-content">{sidebarContent}</div>
        </Modal>
      )}
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            {!chatView && !compact && (
              <button
                className="icon-button"
                aria-label={
                  sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'
                }
                aria-expanded={!sidebarCollapsed}
                onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
              >
                {sidebarCollapsed ? (
                  <PanelLeftOpen size={20} />
                ) : (
                  <PanelLeftClose size={20} />
                )}
              </button>
            )}
            <button
              className="icon-button mobile-menu"
              aria-label="Open navigation"
              aria-expanded={mobile}
              aria-haspopup="dialog"
              onClick={() => setMobile(true)}
            >
              <Menu size={20} />
            </button>
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>{active}</strong>
          </div>
          <div className="topbar-actions">
            <ThemeSelect />
            <button
              className="global-search"
              aria-label="Search workspace"
              onClick={() => setSearch(true)}
            >
              <Search size={15} />
              <span>Search workspace</span>
              <kbd>
                <Command size={10} /> K
              </kbd>
            </button>
            <span className="top-divider" />
            <button
              className="icon-button notification-button"
              aria-label="View notifications"
              onClick={() => setNotifications(true)}
            >
              <Bell size={18} />
              {isDemo && <i />}
            </button>
            {account ? (
              <NavLink
                to="/account"
                className="button small"
                aria-label={`My account, ${account.user.name}`}
              >
                My account
              </NavLink>
            ) : (
              <span className="avatar small">RP</span>
            )}
          </div>
        </header>
        <main id="main-content" tabIndex={-1}>
          <div className="context-row">
            <span className="context-label">
              <span className="live-dot" />
              {liveAssistant
                ? 'Live Assistant · Read-only'
                : takeawayView
                  ? 'Supplied datasets · Historical evaluation'
                  : liveView
                    ? 'Live API · Read-only'
                    : isDemo
                      ? 'Demo workspace · Sample data'
                      : 'API workspace · Integration preview'}
            </span>
            {['/dashboard/demo', '/finance'].includes(location.pathname) && (
              <label className="period-select">
                <CalendarDays size={14} />
                <span className="sr-only">Reporting period</span>
                <select
                  aria-label="Reporting period"
                  value={period}
                  onChange={(e) => setPeriod(e.target.value as '7d' | '30d')}
                >
                  <option value="7d">Last 7 days</option>
                  <option value="30d">Last 30 days</option>
                </select>
                <ChevronDown size={13} />
              </label>
            )}
          </div>
          <Outlet />
        </main>
        <footer className="app-footer">
          <span>
            RestroPilot <span className="footer-dot">/</span> Made for a better
            service.
          </span>
          <span>
            {liveAssistant
              ? 'Agent service · No demo fallback'
              : takeawayView
                ? 'Takeaway model · Current forecast unavailable'
                : liveView
                  ? 'Saved backend records · No demo fallback'
                  : isDemo
                    ? 'Illustrative data · September 2026'
                    : 'Connected services · No demo fallback'}
          </span>
        </footer>
      </div>
      {search && (
        <Modal title="Find your way" onClose={() => setSearch(false)}>
          <SearchInput
            value={query}
            onChange={setQuery}
            placeholder="Search pages…"
            label="Search pages"
          />
          <div className="search-results">
            {searchItems.map((n) => (
              <button key={n.to} onClick={() => go(n.to)}>
                <n.icon size={18} />
                {n.label}
                <ArrowUpRight size={16} />
              </button>
            ))}
            {!searchItems.length && (
              <p>No pages match “{query}”. Try inventory or finance.</p>
            )}
          </div>
        </Modal>
      )}
      {notifications && (
        <Modal
          title="Your attention, please"
          onClose={() => setNotifications(false)}
        >
          {isDemo ? (
            <div className="notification-list">
              <Badge tone="warning">2 sample updates</Badge>
              <button onClick={() => go('/inventory?status=attention')}>
                <Package />
                <span>
                  <strong>3 ingredients need attention</strong>
                  <small>Review mozzarella, tomatoes, and basil.</small>
                </span>
                <ChevronRight />
              </button>
              <button onClick={() => go('/forecast')}>
                <BarChart3 />
                <span>
                  <strong>Takeaway model results</strong>
                  <small>Review measured historical evaluation.</small>
                </span>
                <ChevronRight />
              </button>
            </div>
          ) : (
            <p className="modal-copy">
              Notifications are not available from the current backend.
            </p>
          )}
        </Modal>
      )}
      {guide && (
        <Modal title="Welcome to RestroPilot" onClose={() => setGuide(false)}>
          <div className="guide">
            <p>
              A single workspace to understand your restaurant and prepare for
              what’s next.
            </p>
            <ol>
              <li>
                <strong>Get the big picture.</strong> Explore sales, orders, and
                operating performance.
              </li>
              <li>
                <strong>Prepare for service.</strong> Check stock risk and the
                historical model results. Current demand forecasts are
                unavailable.
              </li>
              <li>
                <strong>Ask a better question.</strong> Review the assistant’s
                evidence and approve, modify, or dismiss its proposal.
              </li>
            </ol>
            <div className="info-box">
              Demo mode uses synthetic fixtures and scripted assistant
              responses. Backend connection reads your existing restaurant and
              inventory APIs.
            </div>
            <button
              className="button primary"
              onClick={() => {
                setGuide(false);
                go('/assistant');
              }}
            >
              Explore the assistant <ArrowUpRight size={16} />
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
