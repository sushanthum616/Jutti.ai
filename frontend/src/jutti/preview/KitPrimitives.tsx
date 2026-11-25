import { Logo } from '../components/Logo';
import { GlassPanel, type GlassVariant } from '../components/GlassPanel';
import { Button, IconButton } from '../components/Button';
import { StatusChip, SourceChip, SyncChip } from '../components/Chip';
import { NavRail } from '../components/NavRail';
import { KitIcon } from './KitIcon';
import { ICONS, NAV_ITEMS } from './kitData';

const LADDER: ReadonlyArray<{ variant: GlassVariant; note: string }> = [
  { variant: 'inner', note: '.45 · no blur' },
  { variant: 'frost', note: '.55 · blur 40 sat 180' },
  { variant: 'tile', note: '.62 · blur 40 sat 180' },
  { variant: 'menu', note: '.72 · blur 40 sat 180' },
  { variant: 'thick', note: '.82 · blur 30 sat 160' },
  { variant: 'smoke', note: 'rgba(40,40,44,.78) · blur 50' },
];

export function KitRail() {
  return (
    <GlassPanel
      as="nav"
      variant="frost"
      aria-label="Main"
      enter="panel"
      className="jt-kit__rail"
    >
      <div className="jt-kit__row" style={{ padding: '4px 8px' }}>
        <Logo size="md" wordmark />
      </div>
      <NavRail items={NAV_ITEMS} />
      <div className="jt-kit__org">
        <span style={{ fontSize: 13, fontWeight: 600 }}>
          Harbor &amp; Vine Group
        </span>
        <span style={{ fontSize: 12, color: '#55565C' }}>
          3 locations · Owner
        </span>
      </div>
    </GlassPanel>
  );
}

export function KitLogos() {
  return (
    <GlassPanel
      as="section"
      variant="tile"
      radius="xl"
      className="jt-kit__section"
      aria-labelledby="kit-logo"
    >
      <h2 id="kit-logo" className="jt-kit__h2">
        Logo
      </h2>
      <div className="jt-kit__row">
        <Logo size="sm" />
        <Logo size="md" />
        <Logo size="md" wordmark />
        <Logo size="lg" />
        <Logo size="lg" animated />
      </div>
      <span className="jt-kit__label">
        sm 24 gloss · md 32 solid · lg 84 gloss · lg animated (au-pop + au-draw)
      </span>
    </GlassPanel>
  );
}

export function KitGlass() {
  return (
    <GlassPanel
      as="section"
      variant="tile"
      radius="xl"
      className="jt-kit__section"
      aria-labelledby="kit-glass"
    >
      <h2 id="kit-glass" className="jt-kit__h2">
        Glass ladder
      </h2>
      <div className="jt-kit__backdrop">
        <div className="jt-kit__row" style={{ alignItems: 'stretch' }}>
          {LADDER.map(({ variant, note }) => (
            <GlassPanel
              key={variant}
              variant={variant}
              className="jt-kit__swatch"
            >
              <span>{variant}</span>
              <span
                className="jt-kit__label"
                style={variant === 'smoke' ? { color: '#E0E0E5' } : undefined}
              >
                {note}
              </span>
            </GlassPanel>
          ))}
        </div>
      </div>
    </GlassPanel>
  );
}

export function KitButtons() {
  return (
    <GlassPanel
      as="section"
      variant="tile"
      radius="xl"
      className="jt-kit__section"
      aria-labelledby="kit-buttons"
    >
      <h2 id="kit-buttons" className="jt-kit__h2">
        Buttons
      </h2>
      <div className="jt-kit__row">
        <Button size="sm">New chat</Button>
        <Button size="md">Save insight</Button>
        <Button size="lg" sheen>
          Start free
        </Button>
        <Button size="md" disabled>
          Disabled
        </Button>
      </div>
      <div className="jt-kit__row">
        <Button variant="glass" size="md">
          View all alerts
        </Button>
        <Button variant="glass" size="lg" icon={<KitIcon d={ICONS.plus} />}>
          Ask JUTTI.AI
        </Button>
        <IconButton label="Notifications, 3 unread" dot>
          <KitIcon d={ICONS.bell} size={18} width={1.7} />
        </IconButton>
        <IconButton label="Previous week" size="sm">
          <KitIcon d={ICONS.chevronLeft} />
        </IconButton>
        <IconButton label="Next week" size="sm">
          <KitIcon d={ICONS.chevronRight} />
        </IconButton>
        <IconButton label="Send" size="sm" variant="primary">
          <KitIcon d={ICONS.send} size={17} />
        </IconButton>
      </div>
      <div className="jt-kit__slab">
        <Button variant="white" size="lg">
          Ask JUTTI.AI why
        </Button>
      </div>
    </GlassPanel>
  );
}

export function KitChips() {
  return (
    <GlassPanel
      as="section"
      variant="tile"
      radius="xl"
      className="jt-kit__section"
      aria-labelledby="kit-chips"
    >
      <h2 id="kit-chips" className="jt-kit__h2">
        Chips
      </h2>
      <div className="jt-kit__row">
        <StatusChip tone="bad">Critical</StatusChip>
        <StatusChip tone="warn">Important</StatusChip>
        <StatusChip tone="info">Info</StatusChip>
        <StatusChip tone="good">Resolved</StatusChip>
      </div>
      <div className="jt-kit__row">
        <StatusChip tone="good" size="md">
          +6.2%
        </StatusChip>
        <StatusChip tone="bad" size="md">
          +1.8 pts
        </StatusChip>
        <StatusChip tone="warn" size="md">
          2 days
        </StatusChip>
        <StatusChip tone="info" size="md">
          flat
        </StatusChip>
      </div>
      <div className="jt-kit__row">
        <SourceChip>POS</SourceChip>
        <SourceChip>POS+QB</SourceChip>
        <SourceChip>QB</SourceChip>
        <SourceChip kind="tag">Invoices · QuickBooks</SourceChip>
        <SourceChip kind="tag">Sales mix · POS</SourceChip>
      </div>
      <div className="jt-kit__row">
        <SyncChip>POS · QuickBooks synced 4 min ago</SyncChip>
      </div>
    </GlassPanel>
  );
}
