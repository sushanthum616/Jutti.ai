import {
  lazy,
  Suspense,
  Component,
  useSyncExternalStore,
  type ReactNode,
} from 'react';
import { BrowserRouter, Route, Routes, Link } from 'react-router-dom';
import Shell from './Shell';
import { getSession, subscribeSession } from '../features/auth/session';
const AuthCallback = lazy(() => import('../features/auth/AuthCallbackPage'));
const Account = lazy(() => import('../features/auth/AccountPage'));
import RestaurantProvider from './RestaurantProvider';
import type { ReportsAccess } from '../features/auth/currentUserApi';
const Dashboard = lazy(() => import('../features/dashboard/DashboardPage'));
const LiveDashboard = lazy(
  () => import('../features/dashboard/LiveDashboardPage'),
);
const Inventory = lazy(() => import('../features/inventory/InventoryPage'));
const LiveInventory = lazy(
  () => import('../features/inventory/LiveInventoryPage'),
);
const Finance = lazy(() => import('../features/finance/FinancePage'));
const LiveConsumption = lazy(
  () => import('../features/inventory/LiveConsumptionPage'),
);
const LiveShortage = lazy(
  () => import('../features/inventory/LiveShortagePage'),
);
const Forecast = lazy(() => import('../features/forecast/ForecastPage'));
const Menu = lazy(() => import('../features/menu/MenuPage'));
const LiveOrders = lazy(() => import('../features/orders/LiveOrdersPage'));
const Orders = lazy(() => import('../features/orders/OrdersPage'));
const Assistant = lazy(() => import('../features/assistant/AssistantPage'));
const Connection = lazy(() => import('../features/connection/ConnectionPage'));
const CreateAccount = lazy(() => import('../features/auth/CreateAccountPage'));
const AccountDemo = lazy(() => import('../features/auth/AccountDemoPage'));
const LiveReports = lazy(() => import('../features/inventory/LiveReportsPage'));
const Login = lazy(() => import('../features/auth/LoginPage'));
const Landing = lazy(() => import('../features/public/LandingPage'));
// Dev-only JUTTI.AI component gallery; `import.meta.env.DEV` is false in production
// builds, so the route and its chunk are dropped there.
const UiKit = import.meta.env.DEV
  ? lazy(() => import('../jutti/preview/UiKitPage'))
  : null;
class ErrorBoundary extends Component<
  { children: ReactNode },
  { error: boolean }
> {
  state = { error: false };
  static getDerivedStateFromError() {
    return { error: true };
  }
  render() {
    return this.state.error ? (
      <div className="state-box" role="alert">
        <h1>Something unexpected happened</h1>
        <p>Reload the workspace to start again.</p>
        <button className="button" onClick={() => window.location.reload()}>
          Reload workspace
        </button>
      </div>
    ) : (
      this.props.children
    );
  }
}
export default function App({
  reportsAccess,
}: {
  reportsAccess?: ReportsAccess;
}) {
  const session = useSyncExternalStore(subscribeSession, getSession);
  const access =
    reportsAccess ??
    (import.meta.env.VITE_AUTHENTICATED_LOW_STOCK === 'true'
      ? undefined
      : ({ mode: 'checkpoint' } as const));

  return (
    <ErrorBoundary>
      <BrowserRouter>
        <RestaurantProvider>
          <Suspense
            fallback={
              <div className="app-loading" role="status">
                <span className="loading-logo">r.</span>Loading your workspace…
              </div>
            }
          >
            <Routes>
              <Route index element={<Landing />} />
              <Route path="login" element={<Login />} />
              <Route path="register" element={<CreateAccount />} />
              <Route path="auth/callback" element={<AuthCallback />} />
              <Route path="account" element={<Account />} />
              <Route path="dashboard" element={<Account />} />
              <Route path="account-demo" element={<AccountDemo />} />
              {UiKit && <Route path="ui-kit" element={<UiKit />} />}
              <Route
                element={
                  <Shell
                    key={session.revision}
                    account={session.account}
                    reportsAccountMode={
                      access === undefined || access.mode === 'account'
                    }
                  />
                }
              >
                <Route path="dashboard/demo" element={<Dashboard />} />
                <Route path="dashboard/live" element={<LiveDashboard />} />
                <Route path="inventory" element={<Inventory />} />
                <Route path="inventory/live" element={<LiveInventory />} />
                <Route
                  path="inventory/reports"
                  element={<LiveReports access={access} />}
                />
                <Route
                  path="inventory/consumption"
                  element={<LiveConsumption />}
                />
                <Route path="inventory/shortages" element={<LiveShortage />} />
                <Route path="finance" element={<Finance />} />
                <Route path="forecast" element={<Forecast />} />
                <Route path="menu" element={<Menu />} />
                <Route path="orders/live" element={<LiveOrders />} />
                <Route path="orders" element={<Orders />} />
                <Route path="assistant" element={<Assistant />} />
                <Route path="connection" element={<Connection />} />
                <Route
                  path="*"
                  element={
                    <div className="state-box">
                      <h1>This page isn’t on the menu.</h1>
                      <p>Let’s get you back to your workspace.</p>
                      <Link to="/dashboard/demo" className="button primary">
                        Back to overview
                      </Link>
                    </div>
                  }
                />
              </Route>
            </Routes>
          </Suspense>
        </RestaurantProvider>
      </BrowserRouter>
    </ErrorBoundary>
  );
}
