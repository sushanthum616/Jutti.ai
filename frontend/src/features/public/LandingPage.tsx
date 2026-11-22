import { CinematicHero } from '../../components/ui/cinematic-landing-hero';
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  ReceiptText,
  Package,
  MessageSquare,
  UtensilsCrossed,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import PublicHeader from './PublicHeader';
import {
  resolveWorkspaceLinks,
  integrationNotice,
} from '../../app/destinations';
import { isDemo, isAgentDemo } from '../../services/apiClient';
import './landing-editorial.css';
import './landing-features.css';

export default function LandingPage() {
  const links = resolveWorkspaceLinks({ isDemo, isAgentDemo }, 'workspace');
  return (
    <div className="landing-page editorial-landing cinematic-landing">
      <a className="skip-link" href="#landing-content">
        Skip to content
      </a>
      <PublicHeader />
      <main id="landing-content">
        <CinematicHero />
        <section
          id="what-we-do"
          className="visual-features public-container"
          aria-labelledby="features-title"
        >
          <div className="editorial-section-title">
            <span className="editorial-kicker">
              ONE WORKSPACE / THREE WAYS IN
            </span>
            <h2 id="features-title">Know where to look.</h2>
          </div>
          <div className="feature-showcase">
            {[
              {
                number: '01',
                title: 'Follow the service.',
                text: isDemo
                  ? 'Explore illustrative orders and captured item-price examples, separate from your restaurant account.'
                  : integrationNotice,
                to: links.orders.to,
                link: links.orders.label,
              },
              {
                number: '02',
                title: 'Understand the stock.',
                text: isDemo
                  ? 'Explore sample balances and ingredient details. Sign in separately to read your restaurant account records.'
                  : integrationNotice,
                to: links.inventory.to,
                link: links.inventory.label,
              },
              {
                number: '03',
                title: 'Ask. Then check.',
                text: links.assistant.description,
                to: links.assistant.to,
                link: links.assistant.label,
              },
            ].map((item) => (
              <article key={item.number}>
                <div
                  className={`feature-illustration feature-illustration-${item.number}`}
                >
                  {item.number === '01' && (
                    <div className="sample-receipt">
                      <div>
                        <ReceiptText size={22} />
                        <span>SAMPLE ORDER</span>
                      </div>
                      <strong>USD 27.00</strong>
                      <span>15 January 2026</span>
                      <div className="receipt-divider" />
                      <p>
                        <Check size={15} /> 1 completed order
                      </p>
                      <div className="receipt-barcode" aria-hidden="true" />
                    </div>
                  )}
                  {item.number === '02' && (
                    <div className="sample-stock">
                      <div>
                        <Package size={22} />
                        <strong>On the shelf</strong>
                        <small>SAMPLE</small>
                      </div>
                      {[
                        ['Rice', '5,000.00 g', 100],
                        ['Chickpeas', '3,000.00 g', 60],
                        ['Tomato', '2,000.00 g', 40],
                      ].map(([name, value, width]) => (
                        <div className="sample-stock-row" key={name}>
                          <span>{name}</span>
                          <strong>{value}</strong>
                          <div aria-hidden="true">
                            <i style={{ width: `${width}%` }} />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                  {item.number === '03' && (
                    <div className="sample-conversation">
                      <span>SAMPLE CONVERSATION</span>
                      <p>How much rice is on hand?</p>
                      <div>
                        <MessageSquare size={22} />
                        <span>
                          The saved balance is <strong>5,000.00 grams.</strong>
                        </span>
                      </div>
                      <Link
                        to={links.inventory.to}
                        title={links.inventory.description}
                      >
                        <Package size={16} /> Explore{' '}
                        {links.inventory.label.toLowerCase()}{' '}
                        <ArrowUpRight size={15} />
                      </Link>
                    </div>
                  )}
                </div>
                <div className="feature-copy">
                  <span className="feature-number">{item.number}</span>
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
          className="service-story public-container"
          aria-labelledby="help-title"
        >
          <div className="service-photo">
            <img
              src="/images/restaurant-interior.jpg"
              alt="Warm restaurant dining room with tables prepared for service"
              loading="lazy"
              width="1800"
              height="1147"
            />
            <div>
              <UtensilsCrossed size={28} />
              <span>
                For the people
                <br />
                <strong>behind every service.</strong>
              </span>
            </div>
          </div>
          <div className="service-story-copy">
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
                    Live reads and illustrative demos are clearly labeled.
                    Missing data stays missing.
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
          </div>
        </section>
        <section className="service-close public-container">
          <div className="close-emblem" aria-hidden="true">
            <UtensilsCrossed size={72} />
            <span />
            <span />
          </div>
          <div>
            <span className="editorial-kicker">TAKE A LOOK INSIDE</span>
            <h2>
              Your next service,
              <br />
              <em>with a little more context.</em>
            </h2>
          </div>
          <div>
            <Link to="/login" className="button primary">
              Sign in to your restaurant{' '}
              <ArrowRight size={18} aria-hidden="true" />
            </Link>
            <p>
              New to RestroPilot? Your restaurant administrator can invite you.
            </p>
            <Link to="/register" className="text-link">
              Create account <ArrowUpRight size={16} aria-hidden="true" />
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
