import {
  ArrowUpRight,
  Package,
  ReceiptText,
  Sparkles,
  UtensilsCrossed,
} from 'lucide-react';
import { Link } from 'react-router-dom';

export function WorkspaceBanner({
  title,
  description,
  eyebrow,
}: {
  title: string;
  description: string;
  eyebrow: string;
}) {
  return (
    <header className="workspace-banner">
      <div className="workspace-banner-copy">
        <span className="workspace-kicker">{eyebrow}</span>
        <h1>{title}</h1>
        <p>{description}</p>
        <Link className="workspace-banner-action" to="/orders/live">
          View orders <ArrowUpRight size={17} aria-hidden="true" />
        </Link>
      </div>
      <nav className="workspace-orbit" aria-label="Explore your restaurant">
        <div className="workspace-orbit-center" aria-hidden="true">
          <UtensilsCrossed size={30} />
        </div>
        <Link to="/orders/live">
          <ReceiptText size={20} aria-hidden="true" />
          <span>
            Order book<small>Completed service</small>
          </span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
        <Link to="/inventory/live">
          <Package size={20} aria-hidden="true" />
          <span>
            Stockroom<small>Saved balances</small>
          </span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
        <Link to="/assistant">
          <Sparkles size={20} aria-hidden="true" />
          <span>
            Assistant<small>Ask. Then check.</small>
          </span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </nav>
    </header>
  );
}
