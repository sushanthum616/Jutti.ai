import type { AnchorHTMLAttributes, Ref } from 'react';
import { Link } from 'react-router-dom';

export interface RouterAnchorProps extends AnchorHTMLAttributes<HTMLAnchorElement> {
  href: string;
  ref?: Ref<HTMLAnchorElement>;
}

/**
 * `<a href>` that navigates with react-router (no full page load). Lets href-based
 * primitives such as NavRail work inside the app: `<NavRail linkAs={RouterAnchor} />`.
 */
export function RouterAnchor({ href, ...rest }: RouterAnchorProps) {
  return <Link to={href} {...rest} />;
}
