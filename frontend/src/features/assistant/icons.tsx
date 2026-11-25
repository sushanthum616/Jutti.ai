/** Stroked 24x24 icon paths copied from Chat.dc.html / NewChat.dc.html. */
export const PATHS = {
  logo: 'M14 4v10.5a4.5 4.5 0 0 1-9 0M19 17.6a.6.6 0 1 0 0 1.2a.6.6 0 1 0 0-1.2',
  plus: 'M12 5v14M5 12h14',
  dashboard: 'M4 13h6V4H4zM14 20h6v-9h-6zM14 4v4h6V4zM4 20h6v-4H4z',
  box: 'M3 7l9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10',
  trend: 'M3 17l6-6 4 4 8-8',
  doc: 'M6 3h9l4 4v14H6zM9 12h7M9 16h7',
  chart: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
  receipt: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6',
  attach:
    'M20 11.5l-7.8 7.8a5 5 0 0 1-7.1-7.1l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7l-8.5 8.5a1.7 1.7 0 0 1-2.4-2.4l7.8-7.8',
  camera: 'M4 8h3l2-3h6l2 3h3v11H4zM12 17a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z',
  pin: 'M12 21s-7-6.2-7-11a7 7 0 1 1 14 0c0 4.8-7 11-7 11z',
  pinDot:
    'M12 21s-7-6.2-7-11a7 7 0 1 1 14 0c0 4.8-7 11-7 11zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
  send: 'M12 19V5M5 12l7-7 7 7',
  check: 'M5 12.5l4.5 4.5L19 7',
  chevronDown: 'M6 9l6 6 6-6',
  chevronLeft: 'M15 6l-6 6 6 6',
  chevronRight: 'M9 6l6 6-6 6',
  close: 'M7 7l10 10M17 7L7 17',
  history: 'M3 12a9 9 0 1 0 3-6.7M3 4v4h4M12 8v4l3 2',
  copy: 'M8 8h11v11H8zM5 15V5h10',
  regenerate: 'M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7',
  stop: 'M7 7h10v10H7z',
} as const;

export type IconName = keyof typeof PATHS;

interface IconProps {
  name: IconName;
  size?: number;
  stroke?: string;
  strokeWidth?: number;
  className?: string;
}

export function Icon({
  name,
  size = 16,
  stroke = 'currentColor',
  strokeWidth = 1.8,
  className,
}: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      aria-hidden="true"
      className={className}
    >
      <path
        d={PATHS[name]}
        fill="none"
        stroke={stroke}
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Glossy J. tile geometry per use: sidebar 32, avatar 34, phone header 34, hero 56. */
const TILE = {
  side: { icon: 18, stroke: 2.8 },
  avatar: { icon: 17, stroke: 2.8 },
  phone: { icon: 18, stroke: 2.8 },
  hero: { icon: 30, stroke: 2.6 },
} as const;

export function JTile({ variant }: { variant: keyof typeof TILE }) {
  const { icon, stroke } = TILE[variant];
  return (
    <span
      className={`jt-ask-jtile jt-ask-jtile--${variant}`}
      aria-hidden="true"
    >
      <svg width={icon} height={icon} viewBox="0 0 24 24" aria-hidden="true">
        <path
          d={PATHS.logo}
          pathLength={variant === 'hero' ? 1 : undefined}
          className={variant === 'hero' ? 'jt-ask-jtile__draw' : undefined}
          fill="none"
          stroke="#F3C969"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </span>
  );
}

/** Which family of checks a tool belongs to, for the agent dot colour and name. */
export function toolFamily(tool: string): {
  name: string;
  tone: 'gold' | 'sage' | 'amber';
  icon: IconName;
} {
  if (/stock|inventory|waste|ingredient/.test(tool))
    return { name: 'Inventory check', tone: 'sage', icon: 'box' };
  if (/sales|compare|revenue|finance/.test(tool))
    return { name: 'Sales check', tone: 'amber', icon: 'trend' };
  return { name: 'JUTTI.AI agent', tone: 'gold', icon: 'logo' };
}
