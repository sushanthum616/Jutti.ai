import type { HTMLAttributes } from 'react';
import '../styles';
import { cx } from './cx';

export interface JuttiRootProps extends HTMLAttributes<HTMLDivElement> {
  /** Paint the full-page #EEEEF1 canvas (min-height 100vh). Off for portals/overlays. */
  canvas?: boolean;
}

/**
 * Isolation boundary. Everything from the JUTTI.AI design must render inside one,
 * so legacy global CSS cannot change it (see base.css).
 */
export function JuttiRoot({
  canvas = false,
  className,
  ...rest
}: JuttiRootProps) {
  return (
    <div
      className={cx('jt-root', canvas && 'jt-canvas', className)}
      {...rest}
    />
  );
}
