import { Link } from 'react-router-dom';
import '../styles';
import '../components/chip.css';
import './states.css';
import { Icon } from './Icon';
import { ICONS } from './nav';

/** States.dc.html "loading": J. tile, relay dots, "Loading your workspace…". Full screen. */
export function AppLoading() {
  return (
    <div className="jt-root jt-canvas">
      <div className="jt-center">
        <div role="status" aria-live="polite" className="jt-loading">
          <span aria-hidden="true" className="jt-loading__tile">
            <Icon d={ICONS.logo} size={44} strokeWidth={2.6} color="#F3C969" />
          </span>
          <span aria-hidden="true" className="jt-loading__dots">
            <span className="jt-loading__dot jt-loading__dot--gold" />
            <span className="jt-loading__dot jt-loading__dot--sage" />
            <span className="jt-loading__dot jt-loading__dot--amber" />
          </span>
          <span className="jt-loading__text">Loading your workspace…</span>
        </div>
      </div>
    </div>
  );
}

/** States.dc.html "crash": error boundary card with Reload. Lives outside the router. */
export function AppCrash({ onReload }: { onReload: () => void }) {
  return (
    <div className="jt-root jt-canvas">
      <div className="jt-center">
        <section
          className="jt-crash mg"
          role="alert"
          aria-labelledby="jt-crash-title"
        >
          <span className="jt-crash__icon">
            <Icon
              d="M12 8v5M12 16.5v.5M10.3 4.2L2.8 17.5A2 2 0 0 0 4.5 20.5h15a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z"
              size={24}
              strokeWidth={2}
              color="#C42F2F"
            />
          </span>
          <h1 id="jt-crash-title" className="jt-state-title">
            Something unexpected happened
          </h1>
          <p className="jt-state-copy">
            This screen hit an error. Your data is safe and nothing was changed.
            Reloading usually fixes it.
          </p>
          <div className="jt-state-actions">
            <button
              type="button"
              className="jt-state-btn jt-state-btn--primary"
              onClick={onReload}
            >
              <Icon
                d="M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6"
                size={15}
                strokeWidth={2}
              />
              Reload
            </button>
            <a
              href="/dashboard/live"
              className="jt-state-btn jt-state-btn--glass"
            >
              Back to Home
            </a>
          </div>
        </section>
      </div>
    </div>
  );
}

/** States.dc.html "notfound": rendered inside the app shell. */
export function NotFoundView({ path }: { path: string }) {
  return (
    <section className="jt-notfound mg" aria-labelledby="jt-nf-title">
      <span aria-hidden="true" className="jt-notfound__big">
        4<span className="jt-notfound__zero">0</span>4
      </span>
      <h1 id="jt-nf-title" className="jt-state-title jt-notfound__title">
        This page isn’t on the menu.
      </h1>
      <p className="jt-state-copy">
        The link may be old, or the page moved. Nothing is wrong with your data.
      </p>
      <span className="jt-chip jt-chip--evidence">{path}</span>
      <div className="jt-state-actions">
        <Link
          to="/dashboard/live"
          className="jt-state-btn jt-state-btn--primary"
        >
          <Icon d={ICONS.home} size={15} strokeWidth={1.9} />
          Back to Home
        </Link>
        <Link to="/assistant" className="jt-state-btn jt-state-btn--glass">
          Ask JUTTI.AI where it went
        </Link>
      </div>
    </section>
  );
}
