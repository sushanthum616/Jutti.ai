import { Link } from 'react-router-dom';
import { JuttiRoot } from '../../jutti';
import { Mark, PathIcon } from './Mark';
import { useHoverPill } from './useHoverPill';
import './public.css';

/** Landing.dc.html sticky frosted nav. Hash links work from any public page. */
const NAV_LINKS = [
  {
    label: 'Product',
    href: '/#product',
    d: 'M4 13h6V4H4zM14 20h6v-9h-6zM14 4v4h6V4zM4 20h6v-4H4z',
  },
  {
    label: 'Agents',
    href: '/#crew',
    d: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0',
  },
  {
    label: 'Trust',
    href: '/#trust',
    d: 'M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6zM9 12l2 2 4-4',
  },
  { label: 'Log in', to: '/login', d: 'M14 4h5v16h-5M10 8l4 4-4 4M14 12H4' },
] as const;

export default function PublicHeader() {
  // Design default before the first hover: { x: 0, y: 0, w: 96, h: 42 }.
  const pill = useHoverPill({ x: 0, y: 0, w: 96, h: 42, i: -1 });
  return (
    <JuttiRoot className="jt-lnav-wrap">
      <nav className="jt-lnav" aria-label="Site">
        <a href="/#top" className="jt-lnav__brand" aria-label="JUTTI.AI home">
          <span className="jt-lnav__tile">
            <Mark size={16} />
          </span>
          <span className="jt-lnav__word" aria-hidden="true">
            JUTTI.AI
          </span>
        </a>
        <div className="jt-lnav__links" onMouseLeave={pill.leave}>
          <span
            aria-hidden="true"
            className="jt-lnav__pill"
            style={pill.pillStyle}
          />
          {NAV_LINKS.map((link, i) => {
            const className = pill.isHovered(i)
              ? 'jt-lnav__link is-hovered'
              : 'jt-lnav__link';
            const content = (
              <>
                <PathIcon d={link.d} size={17} width={1.8} />
                <span className="jt-lnav__label">{link.label}</span>
              </>
            );
            return 'to' in link ? (
              <Link
                key={link.label}
                to={link.to}
                className={className}
                {...pill.itemProps(i)}
              >
                {content}
              </Link>
            ) : (
              <a
                key={link.label}
                href={link.href}
                className={className}
                {...pill.itemProps(i)}
              >
                {content}
              </a>
            );
          })}
        </div>
        <Link to="/register" className="jt-lnav__cta jt-l-cta">
          Start free
        </Link>
      </nav>
    </JuttiRoot>
  );
}
