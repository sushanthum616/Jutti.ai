import {
  ArrowRight,
  ArrowUpRight,
  Check,
  Package,
  ReceiptText,
  MessageSquare,
  UtensilsCrossed,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import PublicHeader from './PublicHeader';
import './landing-editorial.css';

export default function LandingPage() {
  return (
    <div className="landing-page editorial-landing">
      <a className="skip-link" href="#landing-content">
        Skip to content
      </a>
      <PublicHeader />
      <main id="landing-content">
        <section
          className="cinema-hero public-container"
          aria-labelledby="landing-title"
        >
          <div className="cinema-intro">
            <span className="editorial-kicker">
              RESTROPILOT / THE RESTAURANT WORKSPACE
            </span>
            <h1 id="landing-title">
              Behind every service.
              <br />
              <span>A clearer picture.</span>
            </h1>
            <p>
              Know what sold. See what’s in stock.
              <br />
              Get answers you can trace back to the records.
            </p>
            <div className="landing-actions">
              <Link to="/dashboard/demo" className="button primary">
                Explore the demo <ArrowRight size={18} aria-hidden="true" />
              </Link>
              <Link to="/dashboard/live" className="landing-text-link">
                Open live workspace{' '}
                <ArrowUpRight size={17} aria-hidden="true" />
              </Link>
            </div>
          </div>
          <div
            className="cinema-stage"
            aria-label="Illustrative RestroPilot mobile workspace, sample data"
          >
            <div className="cinema-stage-copy">
              <span className="cinema-label">01 / A VIEW OF YOUR SERVICE</span>
              <h2>
                Small details.
                <br />
                The whole picture.
              </h2>
              <p>
                Sales, ingredients and useful answers. Together, wherever the
                service takes you.
              </p>
              <Link to="/inventory/live">
                Explore inventory <ArrowUpRight size={17} aria-hidden="true" />
              </Link>
            </div>
            <div className="cinema-device">
              <div className="cinema-speaker" aria-hidden="true" />
              <div className="cinema-device-top">
                <UtensilsCrossed size={19} aria-hidden="true" />
                <strong>restropilot.</strong>
                <span>Sample</span>
              </div>
              <span className="cinema-label">YOUR WORKSPACE</span>
              <h3>
                Ready for
                <br />
                the next service.
              </h3>
              <div className="cinema-balance">
                <Package size={23} aria-hidden="true" />
                <span>
                  Saved rice balance
                  <strong>
                    5,000.00 <small>g</small>
                  </strong>
                </span>
              </div>
              <div className="cinema-stock-row">
                <span>Chickpeas</span>
                <strong>3,000.00 g</strong>
              </div>
              <div className="cinema-stock-row">
                <span>Tomato</span>
                <strong>2,000.00 g</strong>
              </div>
              <div className="cinema-note">
                <ReceiptText size={18} aria-hidden="true" />
                <p>
                  Every quantity has context.
                  <br />
                  <strong>Ingredients. Units. Records.</strong>
                </p>
              </div>
              <Link to="/assistant" className="cinema-ask">
                <MessageSquare size={18} aria-hidden="true" />
                Ask RestroPilot
                <ArrowUpRight size={17} aria-hidden="true" />
              </Link>
              <span className="cinema-device-caption">
                Illustrative preview · sample balances
              </span>
            </div>
            <div className="cinema-stage-aside">
              <span className="cinema-label">FROM QUESTION TO RECORD</span>
              <p>
                Ask.
                <br />
                Check.
                <br />
                <em>Understand.</em>
              </p>
              <span>
                Follow Assistant evidence
                <br />
                back to your workspace.
              </span>
            </div>
            <div className="cinema-stage-footer">
              <span>BUILT FOR THE WORK BETWEEN SERVICES</span>
              <span>RESTROPILOT — CAPSTONE PREVIEW</span>
            </div>
          </div>
          <p className="cinema-disclaimer">
            Demo uses sample data. Live views require connected team services.
          </p>
        </section>
        <section
          id="what-we-do"
          className="editorial-features public-container"
          aria-labelledby="features-title"
        >
          <div className="editorial-section-title">
            <span className="editorial-kicker">
              ONE WORKSPACE / THREE WAYS IN
            </span>
            <h2 id="features-title">Know where to look.</h2>
          </div>
          <div className="editorial-feature-list">
            {[
              {
                number: '01',
                title: 'Follow the service.',
                text: 'Review completed sales for the dates you choose. Open individual orders to see saved items and captured prices.',
                to: '/dashboard/live',
                link: 'Sales & orders',
              },
              {
                number: '02',
                title: 'Understand the stock.',
                text: 'Read saved balances, inspect recorded movements and waste, and compare a menu plan with the ingredients on hand.',
                to: '/inventory/live',
                link: 'Inventory workspace',
              },
              {
                number: '03',
                title: 'Ask. Then check.',
                text: 'Ask about sales or saved stock and follow the evidence back to the records. Service availability determines what the Assistant can answer.',
                to: '/assistant',
                link: 'Meet the Assistant',
              },
            ].map((item) => (
              <article key={item.number}>
                <span>{item.number}</span>
                <div>
                  <h3>{item.title}</h3>
                  <p>{item.text}</p>
                  <Link to={item.to}>
                    {item.link}
                    <ArrowUpRight size={17} aria-hidden="true" />
                  </Link>
                </div>
              </article>
            ))}
          </div>
        </section>
        <section
          id="how-it-helps"
          className="editorial-principles public-container"
          aria-labelledby="help-title"
        >
          <div>
            <span className="editorial-kicker">
              BUILT FOR THE WORK BETWEEN SERVICES
            </span>
            <h2 id="help-title">
              Less piecing
              <br />
              things together.
            </h2>
            <p>
              RestroPilot is a capstone project connecting restaurant records
              with useful, traceable answers.
            </p>
          </div>
          <ul>
            <li>
              <Check size={18} aria-hidden="true" />
              <div>
                <strong>Keep the context.</strong>
                <p>
                  Restaurant, dates, quantities and units stay close to the
                  information you’re reviewing.
                </p>
              </div>
            </li>
            <li>
              <Check size={18} aria-hidden="true" />
              <div>
                <strong>Know what’s a record.</strong>
                <p>
                  Live reads and illustrative demos are clearly labeled. Missing
                  data stays missing.
                </p>
              </div>
            </li>
            <li>
              <Check size={18} aria-hidden="true" />
              <div>
                <strong>You make the call.</strong>
                <p>
                  Planning previews help you think ahead. They do not reserve
                  stock or place supplier orders.
                </p>
              </div>
            </li>
          </ul>
        </section>
        <section className="editorial-close public-container">
          <div>
            <span className="editorial-kicker">TAKE A LOOK INSIDE</span>
            <h2>
              Your next service,
              <br />
              <em>with a little more context.</em>
            </h2>
          </div>
          <div>
            <Link to="/dashboard/demo" className="button primary">
              Explore the demo <ArrowRight size={18} aria-hidden="true" />
            </Link>
            <p>
              Personal sign-in is being prepared.
              <br />
              Private restaurant access is not enabled yet.
            </p>
            <Link to="/login" className="text-link">
              Sign-in options <ArrowUpRight size={16} aria-hidden="true" />
            </Link>
          </div>
        </section>
      </main>
      <footer className="public-footer public-container">
        <Link to="/" className="public-brand">
          restropilot<span className="brand-dot">.</span>
        </Link>
        <p>A capstone project for restaurant operations.</p>
        <Link to="/login">Sign in</Link>
      </footer>
    </div>
  );
}
