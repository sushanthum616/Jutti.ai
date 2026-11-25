import type { CSSProperties } from 'react';

export interface IconProps {
  /** SVG path data on a 24x24 viewBox (see ICONS in nav.ts). */
  d: string;
  size?: number;
  strokeWidth?: number;
  color?: string;
  className?: string;
  style?: CSSProperties;
}

/** The design's stroked line icon. Always decorative: label the control, not the icon. */
export function Icon({
  d,
  size = 18,
  strokeWidth = 1.7,
  color = 'currentColor',
  className,
  style,
}: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      aria-hidden="true"
      className={className}
      style={style}
    >
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
