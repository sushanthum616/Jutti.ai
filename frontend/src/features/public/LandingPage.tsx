import {
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Check,
  ChefHat,
  Clock3,
  Package,
  Sparkles,
  UtensilsCrossed,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import PublicHeader from './PublicHeader';

const features = [
  {
    icon: BarChart3,
    title: 'See your sales clearly',
    description:
      'Review completed-order counts and recorded revenue for a restaurant and date range.',
    label: 'Live dashboard',
  },
  {
    icon: Package,
    title: 'Keep stock in sight',
    description:
      'Check saved ingredient balances, estimate usage and preview shortages for a planned menu.',
    label: 'Inventory intelligence',
  },
  {
    icon: Sparkles,
    title: 'Ask a better question',
    description:
      'Explore an Assistant designed to explain sales and stock with links to supporting evidence.',
    label: 'Assistant preview',
  },
];

export default function LandingPage() {
  return (
    <div className="landing-page">
      <a className="skip-link" href="#landing-content">
        Skip to content
      </a>
      <PublicHeader />
      <main id="landing-content">
        <section
          className="landing-hero public-container"
          aria-labelledby="landing-title"
        >
          <div className="landing-hero-copy">
            <span className="landing-pill">
              <span />A clearer day starts here
            </span>
            <h1 id="landing-title">
              Less guesswork.
              <br />
              <span>More good service.</span>
            </h1>
            <p>
              Meet RestroPilot. We bring sales, inventory and decision support
              into one restaurant workspace, so you can spend less time piecing
              things together.
            </p>
            <div className="landing-actions">
              <Link to="/dashboard/demo" className="button primary">
                Explore the demo <ArrowRight size={18} aria-hidden="true" />
              </Link>
              <a href="#what-we-do" className="landing-text-link">
                See what we do <ArrowUpRight size={17} aria-hidden="true" />
              </a>
            </div>
            <p className="landing-demo-note">
              Capstone preview · Sample data · No account needed to explore
            </p>
          </div>

          <div
            className="landing-product"
            role="img"
            aria-label="Illustrative RestroPilot workspace with sales, inventory and Assistant panels. Sample data only."
          >
            <div className="landing-product-bar" aria-hidden="true">
              <span>
                <UtensilsCrossed size={16} />
                restropilot.
              </span>
              <small>WORKSPACE PREVIEW</small>
              <span className="landing-window-dots">•••</span>
            </div>
            <div className="landing-product-body" aria-hidden="true">
              <div className="landing-product-title">
                <div>
                  <small>YOUR RESTAURANT, AT A GLANCE</small>
                  <strong>A fresh perspective on your day.</strong>
                </div>
                <span>
                  <ChefHat size={22} />
                </span>
              </div>
              <div className="landing-sample-metrics">
                <div>
                  <span>Recorded sales</span>
                  <strong>
                    $1,240<span>.00</span>
                  </strong>
                  <small>Illustrative USD total</small>
                </div>
                <div>
                  <span>Completed orders</span>
                  <strong>48</strong>
                  <small>Sample service day</small>
                </div>
              </div>
              <div className="landing-sample-chart">
                <div>
                  <strong>Sales at a glance</strong>
                  <span>Sample week</span>
                </div>
                <svg viewBox="0 0 400 120" preserveAspectRatio="none">
                  <path
                    className="landing-chart-grid"
                    d="M0 20H400 M0 60H400 M0 100H400"
                  />
                  <path
                    className="landing-chart-fill"
                    d="M0 98 C25 98 32 57 65 70 S106 107 135 68 S184 71 207 47 S248 73 280 35 S337 58 365 20 S390 17 400 8 V120 H0Z"
                  />
                  <path
                    className="landing-chart-line"
                    d="M0 98 C25 98 32 57 65 70 S106 107 135 68 S184 71 207 47 S248 73 280 35 S337 58 365 20 S390 17 400 8"
                  />
                </svg>
                <div className="landing-chart-days">
                  <span>Mon</span>
                  <span>Tue</span>
                  <span>Wed</span>
                  <span>Thu</span>
                  <span>Fri</span>
                  <span>Sat</span>
                  <span>Sun</span>
                </div>
              </div>
              <div className="landing-stock-row">
                <span className="landing-feature-icon">
                  <Package size={18} />
                </span>
                <div>
                  <strong>Your stock, in view</strong>
                  <span>Ingredients and saved balances</span>
                </div>
                <ArrowUpRight size={16} />
              </div>
            </div>
            <div className="landing-assistant-chip" aria-hidden="true">
              <Sparkles size={19} />
              <div>
                <strong>A little context goes a long way.</strong>
                <span>Ask RestroPilot. Explore the evidence.</span>
              </div>
            </div>
          </div>
        </section>

        <section
          className="landing-about public-container"
          aria-labelledby="about-title"
        >
          <p className="public-eyebrow">WHAT WE ARE</p>
          <h2 id="about-title">
            A thoughtful co-pilot for the people behind the plates.
          </h2>
          <p>
            RestroPilot is a capstone project built around the everyday
            questions of restaurant owners and managers: What sold? What stock
            do we have? What should we look at next?
          </p>
        </section>

        <section
          id="what-we-do"
          className="landing-features public-container"
          aria-labelledby="features-title"
        >
          <div className="landing-section-heading">
            <div>
              <p className="public-eyebrow">WHAT WE DO</p>
              <h2 id="features-title">Bring the daily details together.</h2>
            </div>
            <p>One place to look. More context for your next decision.</p>
          </div>
          <div className="landing-feature-grid">
            {features.map(({ icon: Icon, title, description, label }) => (
              <article className="landing-feature-card" key={title}>
                <span className="landing-feature-icon">
                  <Icon size={23} aria-hidden="true" />
                </span>
                <p className="public-eyebrow">{label}</p>
                <h3>{title}</h3>
                <p>{description}</p>
              </article>
            ))}
          </div>
        </section>

        <section
          id="how-it-helps"
          className="landing-help public-container"
          aria-labelledby="help-title"
        >
          <div>
            <p className="public-eyebrow">HOW WE HELP</p>
            <h2 id="help-title">
              From scattered information
              <br />
              to a clearer next step.
            </h2>
            <p>
              Designed to support your judgment, with the facts and context
              close at hand.
            </p>
            <span className="landing-help-mark" aria-hidden="true">
              <Clock3 size={24} />
              Less searching. More understanding.
            </span>
          </div>
          <ol className="landing-steps">
            <li>
              <span>01</span>
              <div>
                <h3>See what happened</h3>
                <p>
                  Start with sales for an explicit date range, instead of
                  relying on a vague snapshot.
                </p>
              </div>
            </li>
            <li>
              <span>02</span>
              <div>
                <h3>Understand what you have</h3>
                <p>
                  Review ingredient balances and estimated needs before planning
                  your next service.
                </p>
              </div>
            </li>
            <li>
              <span>03</span>
              <div>
                <h3>Make an informed call</h3>
                <p>
                  Use the workspace and supporting evidence to guide decisions.
                  You stay in control.
                </p>
              </div>
            </li>
          </ol>
        </section>

        <section
          className="landing-invitation public-container"
          aria-labelledby="invitation-title"
        >
          <div>
            <span className="landing-pill">
              <Check size={14} aria-hidden="true" />
              Ready to explore
            </span>
            <h2 id="invitation-title">
              Take a look around your next workspace.
            </h2>
            <p>
              The demo is open to explore. Personal sign-in is being prepared.
            </p>
            <div className="landing-actions">
              <Link to="/dashboard/demo" className="button primary">
                Explore the demo <ArrowRight size={18} aria-hidden="true" />
              </Link>
              <Link to="/login" className="button">
                Go to sign in
              </Link>
            </div>
          </div>
          <aside className="landing-preview-note">
            <strong>What’s available in this preview</strong>
            <p>
              The overview and several workspace screens use sample data. Live
              sales and inventory need connected team services. The Assistant is
              still being verified with those services.
            </p>
            <p>
              Personal accounts and private restaurant access are not enabled
              yet.
            </p>
          </aside>
        </section>
      </main>
      <footer className="public-footer public-container">
        <Link to="/" className="public-brand">
          restropilot<span className="brand-dot">.</span>
        </Link>
        <p>Built for the people behind every service.</p>
        <Link to="/login">Sign in</Link>
      </footer>
    </div>
  );
}
