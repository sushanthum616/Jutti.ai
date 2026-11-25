import { JuttiRoot } from '../../jutti';
import PublicHeader from './PublicHeader';
import { AgentCrew, QuestionMarquee } from './landing/AgentCrew';
import { CtaBand, LandingFooter } from './landing/CtaAndFooter';
import { LandingHero } from './landing/LandingHero';
import { ProductVideo } from './landing/ProductVideo';
import {
  HowAndNumbers,
  ReportWhy,
  TrustSection,
} from './landing/StorySections';
import './landing-hero.css';
import './landing-sections.css';

/**
 * JUTTI.AI landing page (Landing.dc.html). Purely presentational: every number on it
 * is illustrative sample content from the design, and it makes no service requests.
 */
export default function LandingPage() {
  return (
    <JuttiRoot canvas className="jtl-page">
      <a className="jtl-skip" href="#top">
        Skip to content
      </a>
      <PublicHeader />
      <div id="top" className="jtl-main">
        <main>
          <LandingHero />
          <ProductVideo />
          <QuestionMarquee />
          <AgentCrew />
          <ReportWhy />
          <HowAndNumbers />
          <TrustSection />
          <CtaBand />
        </main>
        <LandingFooter />
      </div>
    </JuttiRoot>
  );
}
