import { useState } from 'react';
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  Package,
  MessageSquare,
  ReceiptText,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import PublicHeader from './PublicHeader';
import './landing-editorial.css';

const walkthrough = {
  Sales: {
    title: 'Start with the service.',
    detail:
      'Choose a restaurant and dates. Review completed sales, then open the orders behind the total.',
    rows: [
      ['Completed orders', '1'],
      ['Recorded revenue', 'USD 27.00'],
      ['Recorded date', '15 Jan 2026'],
    ],
    to: '/dashboard/live',
    action: 'Open sales reporting',
  },
  Inventory: {
    title: 'See what you have.',
    detail:
      'Read saved quantities with their ingredient, unit and restaurant context. No estimates disguised as stock.',
    rows: [
      ['Rice', '5,000.00 g'],
      ['Chickpeas', '3,000.00 g'],
      ['Tomato', '2,000.00 g'],
    ],
    to: '/inventory/live',
    action: 'Open saved inventory',
  },
  Assistant: {
    title: 'Ask, then check.',
    detail:
      'Ask a restaurant question. Follow the answer’s evidence to its source records. A connected agent is required for live answers.',
    rows: [
      ['Question', 'How much rice is on hand?'],
      ['Sample answer', '5,000.00 grams'],
      ['Evidence destination', 'Live inventory'],
    ],
    to: '/assistant',
    action: 'Open the Assistant',
  },
};
export default function LandingPage() {
  const [tour, setTour] = useState<keyof typeof walkthrough>('Sales');
  const step = walkthrough[tour];
  return (
    <div className="landing-page editorial-landing">
      <a className="skip-link" href="#landing-content">
        Skip to content
      </a>
      <PublicHeader />
      <main id="landing-content">
        <section
          className="product-intro public-container"
          aria-labelledby="landing-title"
        >
          <div className="product-intro-copy">
            <span className="editorial-kicker">
              A WORKSPACE FOR RESTAURANT TEAMS
            </span>
            <h1 id="landing-title">
              Run the service.
              <br />
              <span>Know the details.</span>
            </h1>
            <p>
              Orders, stock and answers. One place to understand what’s
              happening in your restaurant.
            </p>
            <div className="landing-actions">
              <Link to="/login" className="button primary">
                Enter your workspace <ArrowRight size={18} />
              </Link>
              <Link to="/dashboard/demo" className="landing-text-link">
                Explore the demo <ArrowUpRight size={18} />
              </Link>
            </div>
            <div className="intro-footnote">
              Built for the people behind every service.
              <br />
              Live records and sample previews are always labeled.
            </div>
          </div>
          <div className="product-tour">
            <div className="tour-title">
              <span>Inside RestroPilot</span>
              <span className="tour-label">Illustrative walkthrough</span>
            </div>
            <div
              className="tour-switch"
              role="group"
              aria-label="Explore product capabilities"
            >
              {(Object.keys(walkthrough) as (keyof typeof walkthrough)[]).map(
                (name) => (
                  <button
                    key={name}
                    aria-pressed={name === tour}
                    onClick={() => setTour(name)}
                  >
                    {name}
                  </button>
                ),
              )}
            </div>
            <div className="tour-content" aria-live="polite">
              <span className="tour-label">
                SAMPLE RECORDS · NOT A LIVE CONNECTION
              </span>
              <h2>{step.title}</h2>
              <p>{step.detail}</p>
              {tour === 'Sales' && (
                <div className="tour-sales-visual">
                  <div className="tour-receipt">
                    <ReceiptText size={22} />
                    <span>15 JAN 2026</span>
                    <strong>USD 27.00</strong>
                    <small>1 completed order · sample</small>
                  </div>
                  <div className="receipt-bars" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                    <span />
                    <span />
                  </div>
                  <div className="tour-flow">
                    <span>Order completed</span>
                    <ArrowRight size={16} />
                    <span>Sales recorded</span>
                  </div>
                </div>
              )}
              {tour === 'Inventory' && (
                <div className="tour-stock-visual">
                  {step.rows.map(([name, value], i) => (
                    <div key={name}>
                      <div className="stock-visual-icon">
                        <Package size={24} />
                      </div>
                      <div>
                        <span>{name}</span>
                        <strong>{value}</strong>
                        <div className="stock-visual-bar" aria-hidden="true">
                          <i style={{ width: `${[100, 60, 40][i]}%` }} />
                        </div>
                      </div>
                    </div>
                  ))}
                  <small>
                    Relative quantities · not capacity or safety thresholds
                  </small>
                </div>
              )}
              {tour === 'Assistant' && (
                <div className="tour-chat-visual">
                  <div className="tour-question">How much rice is on hand?</div>
                  <div className="tour-answer">
                    <MessageSquare size={24} />
                    <p>
                      Rice has a saved balance of{' '}
                      <strong>5,000.00 grams.</strong>
                    </p>
                  </div>
                  <Link className="tour-evidence" to="/inventory/live">
                    <Package size={20} />
                    <span>
                      Rice · saved inventory
                      <small>View the source record</small>
                    </span>
                    <ArrowUpRight size={17} />
                  </Link>
                  <small>
                    Illustrative conversation · not a live agent answer
                  </small>
                </div>
              )}
              <Link to={step.to}>
                {step.action}
                <ArrowUpRight size={18} />
              </Link>
            </div>
            <div className="tour-bottom">
              Restaurant context → saved records → traceable answers
            </div>
          </div>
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
