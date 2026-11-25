import { LOGO_PATH } from '../../jutti';

/** The bare gold "J." stroke from the design, at any of the sizes the public pages use. */
export function Mark({
  size,
  stroke = 3,
  color = '#F3C969',
}: {
  size: number;
  stroke?: number;
  color?: string;
}) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <path
        d={LOGO_PATH}
        fill="none"
        stroke={color}
        strokeWidth={stroke}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Small stroked icon (one path), used across the landing page. */
export function PathIcon({
  d,
  size,
  stroke = 'currentColor',
  width = 2,
}: {
  d: string;
  size: number;
  stroke?: string;
  width?: number;
}) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <path
        d={d}
        fill="none"
        stroke={stroke}
        strokeWidth={width}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export const ARROW_RIGHT = 'M5 12h14M13 6l6 6-6 6';
export const CHECK = 'M5 12.5l4.5 4.5L19 7';
