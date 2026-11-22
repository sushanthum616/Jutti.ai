import {
  ArrowUpRight,
  Package,
  ReceiptText,
  Sparkles,
  UtensilsCrossed,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import type { WorkspaceLinks } from '../app/destinations';

export function WorkspaceBanner({
  title,
  description,
  eyebrow,
  links,
}: {
  title: string;
  description: string;
  eyebrow: string;
  links: WorkspaceLinks;
}) {
  return (
    <header className="workspace-banner">
      <div className="workspace-banner-copy">
        <span className="workspace-kicker">{eyebrow}</span>
        <h1>{title}</h1>
        <p>{description}</p>
        <Link
          className="workspace-banner-action"
          to={links.orders.to}
          title={links.orders.description}
        >
          {links.orders.label} <ArrowUpRight size={17} aria-hidden="true" />
        </Link>
      </div>
      <nav className="workspace-orbit" aria-label="Explore your restaurant">
        <div className="workspace-orbit-center" aria-hidden="true">
          <UtensilsCrossed size={30} />
        </div>
        <Link to={links.orders.to} title={links.orders.description}>
          <ReceiptText size={20} aria-hidden="true" />
          <span>
            {links.orders.label}
            <small>
              {links.orders.group === 'examples'
                ? 'Illustrative sample'
                : 'Compatible backend required'}
            </small>
          </span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
        <Link to={links.inventory.to} title={links.inventory.description}>
          <Package size={20} aria-hidden="true" />
          <span>
            {links.inventory.label}
            <small>
              {links.inventory.group === 'examples'
                ? 'Illustrative sample'
                : 'Compatible backend required'}
            </small>
          </span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
        <Link to={links.assistant.to} title={links.assistant.description}>
          <Sparkles size={20} aria-hidden="true" />
          <span>
            {links.assistant.label}
            <small>
              {links.assistant.group === 'examples'
                ? 'Scripted examples'
                : 'Server-configured restaurant'}
            </small>
          </span>
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </nav>
    </header>
  );
}
