import type {
  CSSProperties,
  ElementType,
  HTMLAttributes,
  ReactNode,
} from 'react';
import '../styles';
import './glass.css';
import { cx } from './cx';

export type GlassVariant =
  'inner' | 'frost' | 'tile' | 'menu' | 'thick' | 'smoke';
export type GlassRadius = 'xl' | 'lg' | 'md' | 'sm';
export type GlassEntrance = 'panel' | 'card';

export interface GlassPanelProps extends HTMLAttributes<HTMLElement> {
  variant?: GlassVariant;
  /** Element to render: div, section, aside, nav, header, form... */
  as?: ElementType;
  /** Override the variant's default radius (xl 34, lg 28, md 20, sm 16). */
  radius?: GlassRadius;
  /** Frosted entrance animation from the dashboard. */
  enter?: GlassEntrance;
  /** Entrance delay in seconds (design staggers panels .1s to .8s). */
  enterDelay?: number;
  children?: ReactNode;
}

/** Fallback hook classes from the design (@supports / reduced-transparency). */
function fallbackClass(variant: GlassVariant): string | undefined {
  if (variant === 'smoke') return 'mg-smoke jt-cc';
  if (variant === 'inner') return undefined;
  return 'mg';
}

export function GlassPanel({
  variant = 'frost',
  as: Tag = 'div',
  radius,
  enter,
  enterDelay,
  className,
  style,
  children,
  ...rest
}: GlassPanelProps) {
  const delayStyle =
    enterDelay === undefined
      ? style
      : ({ ...style, '--jt-enter-delay': `${enterDelay}s` } as CSSProperties);
  return (
    <Tag
      className={cx(
        'jt-glass',
        `jt-glass--${variant}`,
        fallbackClass(variant),
        radius && `jt-glass--r-${radius}`,
        enter && `jt-glass--enter-${enter}`,
        className,
      )}
      style={delayStyle}
      {...rest}
    >
      {children}
    </Tag>
  );
}
