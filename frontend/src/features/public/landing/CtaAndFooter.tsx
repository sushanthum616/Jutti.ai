import { Link } from 'react-router-dom';
import { Mark } from '../Mark';

/** Dark slab: "Ask your first question today." with the floating phone mock. */
export function CtaBand() {
  return (
    <section aria-labelledby="jt-cta" className="jt-reveal jtl-section--plain">
      <div className="jtl-ctaband jtl-slab">
        <div className="jtl-ctaband__copy">
          <span className="jtl-ctaband__mark">
            <Mark size={24} stroke={2.6} />
          </span>
          <h2 id="jt-cta" className="jt-pophead jtl-ctaband__h">
            Ask your first question <span className="jtl-gold">today.</span>
          </h2>
          <div className="jtl-ctaband__btns">
            <Link to="/register" className="jt-l-cta jtl-btn jtl-btn--white">
              Start free
            </Link>
            <Link
              to="/login"
              state={{ openDemo: true }}
              className="jt-l-cta jtl-btn jtl-btn--ghost"
            >
              Book a demo
            </Link>
          </div>
        </div>
        <div aria-hidden="true" className="jtl-phone-wrap">
          <div className="jtl-phone">
            <div className="jtl-phone__screen">
              <div className="jtl-phone__top">
                <span className="jtl-phone__tile jtl-gloss">
                  <Mark size={13} />
                </span>
                <span className="jtl-phone__word">JUTTI.AI</span>
                <span className="jtl-phone__loc jtl-frost">Downtown</span>
              </div>
              <span className="jtl-phone__q jtl-gloss">
                What should I reorder?
              </span>
              <span className="jtl-phone__agent">
                <span />
                Inventory agent
              </span>
              <span className="jtl-phone__a">
                Chicken thigh runs out Friday around 7 PM.
              </span>
              <div className="jtl-phone__rec jtl-tile">
                <span className="jtl-phone__kicker">Recommendation</span>
                <span className="jtl-phone__rec-t">
                  Order 120 lb by Thursday
                </span>
                <span className="jtl-phone__approve jtl-gloss">Approve</span>
              </div>
              <div className="jtl-phone__ask">
                Ask anything…
                <span className="jtl-phone__send jtl-gloss">
                  <svg width="12" height="12" viewBox="0 0 24 24">
                    <path
                      d="M12 19V5M5 12l7-7 7 7"
                      fill="none"
                      stroke="#F3C969"
                      strokeWidth="2.6"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

/**
 * Footer pill. Product/Agents jump to their sections; Privacy, Terms and Contact have no
 * pages in the app yet, so they render as plain labels rather than dead links.
 */
export function LandingFooter() {
  return (
    <footer className="jtl-footer">
      <div className="jtl-footer__pill jtl-frost">
        <span className="jtl-footer__brand">
          <span className="jtl-footer__tile jtl-gloss">
            <Mark size={14} />
          </span>
          <span className="jtl-footer__word">JUTTI.AI</span>
          <span className="jtl-footer__c">© 2026</span>
        </span>
        <a href="#product" className="jtl-footer__link">
          Product
        </a>
        <a href="#crew" className="jtl-footer__link">
          Agents
        </a>
        <span className="jtl-footer__link">Privacy</span>
        <span className="jtl-footer__link">Terms</span>
        <span className="jtl-footer__link">Contact</span>
      </div>
    </footer>
  );
}
