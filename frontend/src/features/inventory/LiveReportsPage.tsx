import './reports.css';
import {
  accountAccessToken,
  getSession,
  subscribeSession,
} from '../auth/session';
import {
  useCallback,
  useEffect,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from 'react';
import { Button } from '../../jutti';
import { useResource } from '../../hooks/useResource';
import { useRestaurant } from '../../app/restaurantContext';
import { getRestaurants } from '../connection/api';
import { getAccountLowStock, getLowStock, getHistory } from './reportApi';
import {
  AccountError,
  getCurrentUser,
  type AccountSession,
  type CurrentUser,
  type ReportsAccess,
} from '../auth/currentUserApi';
import { LoadingCard, MessageCard, ToneChip } from '../orders/pageParts';
import { ReportAssessment, ReportIntro } from './reports/ReportAssessment';
import type { HistoryLoader } from './reports/ReportInspector';
import {
  ReportFooter,
  ReportFrame,
  ReportGate,
  type ReportChip,
} from './reports/ReportFrame';
import type { ReportRestaurant } from './reports/reportModel';

type Exporter = (() => void) | null;
type SetExporter = (exporter: Exporter) => void;

const READ_ONLY: ReportChip = { tone: 'muted', label: 'Read-only' };
const roleName = (role: string) => role.charAt(0).toUpperCase() + role.slice(1);
const accountChips = (account: CurrentUser): ReportChip[] => [
  { tone: 'good', label: `Verified account · ${roleName(account.user.role)}` },
  {
    tone: 'ink',
    label: `${account.restaurant.name} · ${account.restaurant.timezone}`,
  },
  READ_ONLY,
];

function LegacyAssessment({
  restaurant,
  setExporter,
  footer,
}: {
  restaurant: ReportRestaurant;
  setExporter: SetExporter;
  footer: ReactNode;
}) {
  const loader = useCallback(
    (signal: AbortSignal) => getLowStock(restaurant.id, signal),
    [restaurant.id],
  );
  const { account } = useSyncExternalStore(subscribeSession, getSession);
  const loadHistory = useCallback<HistoryLoader>(
    async (ingredient, before, signal) => {
      if (
        !account ||
        account !== getSession().account ||
        account.restaurant.id !== restaurant.id
      )
        throw new AccountError(
          'denied',
          'Select your verified restaurant to inspect movement history.',
        );
      return getHistory(
        account,
        accountAccessToken(),
        ingredient,
        before,
        signal,
      );
    },
    [account, restaurant.id],
  );
  return (
    <ReportAssessment
      restaurant={restaurant}
      loader={loader}
      loadHistory={
        account &&
        account.restaurant.id === restaurant.id &&
        account.user.role !== 'staff'
          ? loadHistory
          : undefined
      }
      footer={footer}
      onExportChange={setExporter}
    />
  );
}

/** Checkpoint mode: the restaurant comes from the shared picker (old RestaurantScope). */
function CheckpointReports({
  exporter,
  setExporter,
}: {
  exporter: Exporter;
  setExporter: SetExporter;
}) {
  const { restaurant, selectRestaurant } = useRestaurant();
  const { data, loading, error, retry } = useResource(getRestaurants);
  const selected = data?.find((item) => item.id === restaurant?.id);
  const picker = {
    options: (data ?? []).map((r) => ({ id: r.id, label: r.name })),
    value: selected?.id ?? null,
    onPick: (id: number) =>
      selectRestaurant(data?.find((r) => r.id === id) ?? null),
    onRefresh: retry,
    refreshing: loading,
  };
  const chips: ReportChip[] = [
    { tone: 'warn', label: 'Checkpoint mode · not signed in' },
    READ_ONLY,
  ];
  const footer = <ReportFooter account={false} />;
  const missing = !!data && data.length > 0 && !!restaurant && !selected;
  return (
    <ReportFrame
      chips={chips}
      picker={picker}
      onExport={selected ? exporter : null}
    >
      {missing ? (
        <div role="status" className="jt-rp-banner">
          <ToneChip tone="warn">Restaurant removed</ToneChip>
          <span>
            The previous restaurant is no longer available. Choose another
            restaurant above.
          </span>
        </div>
      ) : null}
      {selected ? (
        <LegacyAssessment
          key={selected.id}
          restaurant={selected}
          setExporter={setExporter}
          footer={footer}
        />
      ) : (
        <div className="jt-rp-main">
          <ReportIntro restaurantName={null} />
          {loading ? <LoadingCard label="Reading your restaurants…" /> : null}
          {error ? (
            <MessageCard
              kind="error"
              title="Couldn’t load restaurants"
              actions={<Button onClick={retry}>Try again</Button>}
            >
              <p>{error}</p>
            </MessageCard>
          ) : null}
          {data && data.length === 0 ? (
            <MessageCard kind="empty" title="No restaurants yet">
              <p>No restaurants were returned by the backend.</p>
            </MessageCard>
          ) : null}
          {data && data.length > 0 ? (
            <MessageCard kind="empty" title="Choose a restaurant">
              <p>Pick a restaurant above to see its saved stock assessment.</p>
            </MessageCard>
          ) : null}
          {footer}
        </div>
      )}
    </ReportFrame>
  );
}

function ScopedAssessment({
  account,
  session,
  onRefreshAccount,
  setExporter,
}: {
  account: CurrentUser;
  session: AccountSession;
  onRefreshAccount: () => void;
  setExporter: SetExporter;
}) {
  const { accessToken, expiresAt } = session;
  const loader = useCallback(
    async (signal: AbortSignal) => {
      if (Date.now() >= expiresAt)
        throw new AccountError(
          'signed-out',
          'Your sign-in has expired. Please sign in again.',
        );
      return getAccountLowStock(account, accessToken, signal);
    },
    [account, accessToken, expiresAt],
  );
  const loadHistory = useCallback<HistoryLoader>(
    async (ingredient, before, signal) => {
      if (!Number.isFinite(expiresAt) || Date.now() >= expiresAt)
        throw new AccountError(
          'signed-out',
          'Your sign-in has expired. Please sign in again.',
        );
      return getHistory(account, accessToken, ingredient, before, signal);
    },
    [account, accessToken, expiresAt],
  );
  return (
    <ReportAssessment
      restaurant={account.restaurant}
      loader={loader}
      loadHistory={loadHistory}
      introActions={
        <Button variant="glass" onClick={onRefreshAccount}>
          Refresh account
        </Button>
      }
      footer={<ReportFooter account />}
      onExportChange={setExporter}
    />
  );
}

function AccountAssessment({
  session,
  exporter,
  setExporter,
}: {
  session: AccountSession;
  exporter: Exporter;
  setExporter: SetExporter;
}) {
  const { accessToken, expiresAt } = session;
  const loadAccount = useCallback(
    async (signal: AbortSignal) => {
      if (!Number.isFinite(expiresAt) || Date.now() >= expiresAt)
        throw new AccountError(
          'signed-out',
          'Your sign-in has expired. Please sign in again.',
        );
      return getCurrentUser(accessToken, signal);
    },
    [accessToken, expiresAt],
  );
  const { data, loading, error, retry } = useResource(loadAccount);
  if (!data)
    return (
      <ReportFrame chips={[READ_ONLY]} onExport={null}>
        <div className="jt-rp-main">
          <ReportIntro restaurantName={null} />
          {loading ? <LoadingCard label="Checking your account…" /> : null}
          {error ? (
            <MessageCard
              kind="error"
              title="Couldn’t verify your account"
              actions={<Button onClick={retry}>Try again</Button>}
            >
              <p>{error}</p>
            </MessageCard>
          ) : null}
          <ReportFooter account />
        </div>
      </ReportFrame>
    );
  if (data.user.role === 'staff')
    return (
      <ReportFrame
        chips={[{ tone: 'muted', label: 'Signed in · Staff' }]}
        onExport={null}
      >
        <ReportGate
          alert
          title="Owner or manager access needed"
          body="Stock assessment requires owner or manager access. Stock reports show costs and ledger corrections, so they’re limited to owners and managers. Ask your owner for access."
        />
      </ReportFrame>
    );
  return (
    <ReportFrame chips={accountChips(data)} onExport={exporter}>
      <ScopedAssessment
        account={data}
        session={session}
        onRefreshAccount={retry}
        setExporter={setExporter}
      />
    </ReportFrame>
  );
}

function AccountReports({
  session,
  exporter,
  setExporter,
}: {
  session: AccountSession | null;
  exporter: Exporter;
  setExporter: SetExporter;
}) {
  const expiresAt = session?.expiresAt;
  const [expiredAt, setExpiredAt] = useState<number | undefined>();
  useEffect(() => {
    if (expiresAt === undefined || !Number.isFinite(expiresAt)) return;
    let timer: number;
    const checkExpiry = () => {
      const remaining = expiresAt - Date.now();
      if (remaining <= 0) setExpiredAt(expiresAt);
      else
        timer = window.setTimeout(
          checkExpiry,
          Math.min(2_147_483_647, remaining),
        );
    };
    timer = window.setTimeout(
      checkExpiry,
      Math.min(2_147_483_647, Math.max(0, expiresAt - Date.now())),
    );
    return () => window.clearTimeout(timer);
  }, [expiresAt]);
  if (!session || expiredAt === expiresAt) {
    const expired = !!session;
    return (
      <ReportFrame
        chips={[{ tone: 'warn', label: 'Not signed in' }]}
        onExport={null}
      >
        <ReportGate
          title={
            expired
              ? 'Your sign-in has expired'
              : 'Sign in to see stock reports'
          }
          body={
            expired
              ? 'For safety, reports close when a session ends. Sign in again to pick up where you left off.'
              : 'Sign in to view your restaurant’s stock assessment. Movement history and waste reports are only shown to a signed-in owner or manager.'
          }
          cta="Go to sign in"
        />
      </ReportFrame>
    );
  }
  return (
    <AccountAssessment
      session={session}
      exporter={exporter}
      setExporter={setExporter}
    />
  );
}

/** Legacy session mode (VITE_AUTHENTICATED_LOW_STOCK): the signed-in account's restaurant. */
function SessionReports({
  exporter,
  setExporter,
}: {
  exporter: Exporter;
  setExporter: SetExporter;
}) {
  const { account } = useSyncExternalStore(subscribeSession, getSession);
  if (!account)
    return (
      <ReportFrame
        chips={[{ tone: 'warn', label: 'Not signed in' }]}
        onExport={null}
      >
        <ReportGate
          title="Sign in to see stock reports"
          body="Please sign in to view your restaurant report."
          cta="Go to sign in"
        />
      </ReportFrame>
    );
  if (account.user.role === 'staff')
    return (
      <ReportFrame
        chips={[{ tone: 'muted', label: 'Signed in · Staff' }]}
        onExport={null}
      >
        <ReportGate
          alert
          title="Owner or manager access needed"
          body="This report requires owner or manager access."
        />
      </ReportFrame>
    );
  return (
    <ReportFrame chips={accountChips(account)} onExport={exporter}>
      <LegacyAssessment
        key={account.restaurant.id}
        restaurant={account.restaurant}
        setExporter={setExporter}
        footer={<ReportFooter account />}
      />
    </ReportFrame>
  );
}

/** /inventory/reports: stock assessment → movement history → recorded waste (read-only). */
export default function LiveReportsPage({
  access,
}: {
  access?: ReportsAccess;
}) {
  const [exporter, setExporterState] = useState<Exporter>(null);
  const setExporter = useCallback<SetExporter>(
    (fn) => setExporterState(() => fn),
    [],
  );
  const sessionMode =
    access === undefined &&
    import.meta.env.VITE_AUTHENTICATED_LOW_STOCK === 'true';
  const resolvedAccess = access ?? { mode: 'account', session: null };
  if (sessionMode)
    return <SessionReports exporter={exporter} setExporter={setExporter} />;
  if (resolvedAccess.mode === 'checkpoint')
    return <CheckpointReports exporter={exporter} setExporter={setExporter} />;
  return (
    <AccountReports
      session={resolvedAccess.session}
      exporter={exporter}
      setExporter={setExporter}
    />
  );
}
