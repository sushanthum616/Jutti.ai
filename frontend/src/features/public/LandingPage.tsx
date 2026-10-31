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
          className="editorial-hero public-container"
          aria-labelledby="landing-title"
        >
          <div className="editorial-intro">
            <span className="editorial-kicker">
              RESTROPILOT / RESTAURANT OPERATIONS
            </span>
            <h1 id="landing-title">
              A good service
              <br />
              starts{' '}
              <em>
                behind
                <br />
                the scenes.
              </em>
            </h1>
            <p>
              Sales, stock and the questions in between. A practical workspace
              for the people running the restaurant.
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
            <p className="editorial-footnote">
              Capstone preview. Demo uses sample data; live views need connected
              team services.
            </p>
          </div>
          <div
            className="service-board"
            aria-label="Illustrative service board, sample data"
          >
            <div className="service-board-top">
              <UtensilsCrossed size={22} aria-hidden="true" />
              <span>THE SERVICE BOARD</span>
              <span>PREVIEW</span>
            </div>
            <div className="service-board-title">
              <h2>Before the next order.</h2>
              <p>A few things worth knowing.</p>
            </div>
            <div className="service-ticket">
              <div>
                <ReceiptText size={19} aria-hidden="true" />
                <span>01 / SALES RECORD</span>
              </div>
              <strong>What did we serve?</strong>
              <p>
                Choose a restaurant and reporting period. See completed orders
                and recorded revenue.
              </p>
              <span className="ticket-foot">
                Your records, in one view{' '}
                <ArrowRight size={16} aria-hidden="true" />
              </span>
            </div>
            <div className="service-stock">
              <div>
                <span>02 / INGREDIENT CHECK</span>
                <Package size={20} aria-hidden="true" />
              </div>
              <table>
                <caption>Illustrative saved balances</caption>
                <thead>
                  <tr>
                    <th>Ingredient</th>
                    <th>On hand</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>Rice</td>
                    <td>5,000 g</td>
                  </tr>
                  <tr>
                    <td>Chickpeas</td>
                    <td>3,000 g</td>
                  </tr>
                  <tr>
                    <td>Tomato</td>
                    <td>2,000 g</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <Link to="/assistant" className="service-question">
              <MessageSquare size={21} aria-hidden="true" />
              <span>
                Have a question?<strong>Ask RestroPilot</strong>
              </span>
              <ArrowUpRight size={20} aria-hidden="true" />
            </Link>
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
