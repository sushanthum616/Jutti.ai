import {
  useState,
  type CSSProperties,
  type ElementType,
  type FocusEvent,
  type MouseEvent,
} from 'react';
import '../styles';
import './navrail.css';
import { cx } from './cx';

export interface NavRailItem {
  label: string;
  href: string;
  /** SVG path data (24x24 viewBox, stroked), as in the design's icon set. */
  icon: string;
  active?: boolean;
  /** Count badge, e.g. 3 open shortages. 0/undefined hides it. */
  badge?: number;
}

export interface NavRailProps {
  items: ReadonlyArray<NavRailItem>;
  className?: string;
  /**
   * Element used for each link. Defaults to a plain `<a href>`. Pass a router adapter
   * (it receives `href`, e.g. `RouterAnchor` from jutti/app) for client-side navigation.
   */
  linkAs?: ElementType;
}

interface PillBox {
  y: number;
  h: number;
}

/**
 * The list of links inside the rail. Put it in `<GlassPanel as="nav" aria-label="Main">`
 * (the landmark belongs to the whole rail: logo, links and the org card).
 */
export function NavRail({
  items,
  className,
  linkAs: Link = 'a',
}: NavRailProps) {
  const [box, setBox] = useState<PillBox>({ y: 0, h: 40 });
  const [on, setOn] = useState(false);

  function follow(
    event: MouseEvent<HTMLAnchorElement> | FocusEvent<HTMLAnchorElement>,
  ) {
    const el = event.currentTarget;
    setBox({ y: el.offsetTop, h: el.offsetHeight });
    setOn(true);
  }

  function leaveOnBlur(event: FocusEvent<HTMLElement>) {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null))
      setOn(false);
  }

  const pillStyle = {
    height: `${box.h}px`,
    '--jt-nav-y': `${box.y}px`,
  } as CSSProperties;

  return (
    <div
      className={cx('jt-nav', className)}
      onMouseLeave={() => setOn(false)}
      onBlur={leaveOnBlur}
    >
      <span
        aria-hidden="true"
        className={cx('jt-nav__pill', on && 'jt-nav__pill--on')}
        style={pillStyle}
      />
      {items.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          aria-current={item.active ? 'page' : undefined}
          className={cx('jt-nav__item', item.active && 'jt-nav__item--active')}
          onMouseEnter={follow}
          onFocus={follow}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
            <path
              d={item.icon}
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span>{item.label}</span>
          {item.badge ? (
            <>
              <span className="jt-nav__badge" aria-hidden="true">
                {item.badge}
              </span>
              <span className="jt-sr-only">, {item.badge} new</span>
            </>
          ) : null}
        </Link>
      ))}
    </div>
  );
}
