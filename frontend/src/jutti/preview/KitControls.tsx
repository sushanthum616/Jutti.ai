import { useState } from 'react';
import { GlassPanel } from '../components/GlassPanel';
import { Input } from '../components/Input';
import { SegmentedControl } from '../components/SegmentedControl';
import { ThinkingDots } from '../components/ThinkingDots';
import { Toast } from '../components/Toast';

type Period = 'week' | 'month';
type Briefing = 'today' | 'week';
type Mode = 'login' | 'signup';
type Locations = '1' | '2-5' | '6+';

const PERIODS = [
  { value: 'week', label: 'Weekly' },
  { value: 'month', label: 'Monthly' },
] as const;
const BRIEFINGS = [
  { value: 'today', label: 'Today' },
  { value: 'week', label: 'This week' },
] as const;
const MODES = [
  { value: 'login', label: 'Log in' },
  { value: 'signup', label: 'Sign up' },
] as const;
const LOCATIONS = [
  { value: '1', label: 'Just one' },
  { value: '2-5', label: '2 to 5' },
  { value: '6+', label: '6 or more' },
] as const;

export function KitSegmented() {
  const [period, setPeriod] = useState<Period>('week');
  const [briefing, setBriefing] = useState<Briefing>('today');
  return (
    <GlassPanel
      as="section"
      variant="tile"
      radius="xl"
      className="jt-kit__section"
      aria-labelledby="kit-seg"
    >
      <h2 id="kit-seg" className="jt-kit__h2">
        Segmented control
      </h2>
      <span className="jt-kit__label">light · sm (chart period)</span>
      <div className="jt-kit__row">
        <SegmentedControl
          label="Chart period"
          size="sm"
          options={PERIODS}
          value={period}
          onChange={setPeriod}
        />
      </div>
      <span className="jt-kit__label">dark · sm (morning briefing slab)</span>
      <div className="jt-kit__slab">
        <SegmentedControl
          label="Briefing period"
          tone="dark"
          size="sm"
          options={BRIEFINGS}
          value={briefing}
          onChange={setBriefing}
        />
      </div>
    </GlassPanel>
  );
}

export function KitControlCenter() {
  const [mode, setMode] = useState<Mode>('login');
  const [locations, setLocations] = useState<Locations>('2-5');
  return (
    <GlassPanel
      as="section"
      variant="tile"
      radius="xl"
      className="jt-kit__section"
      aria-labelledby="kit-cc"
    >
      <h2 id="kit-cc" className="jt-kit__h2">
        Control Center (dark glass)
      </h2>
      <GlassPanel
        as="form"
        variant="smoke"
        className="jt-kit__cc"
        style={{ borderRadius: 30 }}
        aria-label="Log in"
      >
        <SegmentedControl
          label="Log in or sign up"
          tone="cc"
          fullWidth
          options={MODES}
          value={mode}
          onChange={setMode}
        />
        <div
          className="jt-cc-module"
          style={{
            padding: 16,
            borderRadius: 22,
            display: 'flex',
            flexDirection: 'column',
            gap: 14,
          }}
        >
          <span style={{ fontSize: 15, fontWeight: 700 }}>
            Log in with email
          </span>
          <Input
            variant="cc"
            label="Email"
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
          />
          <Input
            variant="cc"
            label="Password"
            type="password"
            revealable
            autoComplete="current-password"
            placeholder="Your password"
            hint="At least 8 characters, with a number or symbol."
          />
        </div>
        <SegmentedControl
          label="Locations"
          tone="cc"
          fullWidth
          options={LOCATIONS}
          value={locations}
          onChange={setLocations}
        />
      </GlassPanel>
    </GlassPanel>
  );
}

export function KitFields() {
  return (
    <GlassPanel
      as="section"
      variant="tile"
      radius="xl"
      className="jt-kit__section"
      aria-labelledby="kit-fields"
    >
      <h2 id="kit-fields" className="jt-kit__h2">
        Inputs · light
      </h2>
      <Input
        label="Search or ask JUTTI.AI"
        hideLabel
        type="search"
        placeholder="Search or ask JUTTI.AI…   ⌘K"
      />
      <Input
        label="Restaurant name"
        placeholder="Business name"
        hint="Shown on reports and invoices."
      />
    </GlassPanel>
  );
}

export function KitFeedback() {
  return (
    <GlassPanel
      as="section"
      variant="tile"
      radius="xl"
      className="jt-kit__section"
      aria-labelledby="kit-feedback"
    >
      <h2 id="kit-feedback" className="jt-kit__h2">
        Thinking &amp; toasts
      </h2>
      <ThinkingDots />
      <ThinkingDots label="Checking stock" hideLabel />
      <div className="jt-kit__stack" style={{ alignItems: 'flex-start' }}>
        <Toast>Sent to Restaurant Depot</Toast>
        <Toast tone="error">Couldn’t reach QuickBooks</Toast>
        <Toast tone="info">Morning briefing is ready</Toast>
      </div>
    </GlassPanel>
  );
}
