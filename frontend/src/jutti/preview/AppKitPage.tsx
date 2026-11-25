import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button, SegmentedControl, SyncChip } from '..';
import {
  BriefingSlab,
  DateRangePicker,
  ICONS,
  Icon,
  KpiGrid,
  KpiTile,
  NotificationBell,
  PageHeader,
  Panel,
  PhoneHeader,
  PhoneHeaderButton,
  Pill,
  PillRow,
  RecommendationCard,
  Sheet,
  SheetModule,
  SlabButton,
  SlabHighlight,
  StackedList,
  StackedRow,
  defaultRange,
  type DateRangeValue,
} from '../app';

const LOCS = ['All', 'Downtown', 'Mission', 'Oakland'] as const;
type Loc = (typeof LOCS)[number];

/** Dev-only gallery of the jutti/app blocks, rendered inside the real Shell. */
export default function AppKitPage() {
  const [loc, setLoc] = useState<Loc>('All');
  const [range, setRange] = useState<DateRangeValue>(() =>
    defaultRange(new Date()),
  );
  const [sheet, setSheet] = useState(false);
  return (
    <>
      <PageHeader
        left={
          <>
            <SegmentedControl
              label="Location"
              options={LOCS.map((l) => ({ value: l, label: l }))}
              value={loc}
              onChange={setLoc}
            />
            <DateRangePicker value={range} onChange={setRange} />
            <SyncChip>POS · QuickBooks synced 4 min ago</SyncChip>
          </>
        }
        right={
          <>
            <NotificationBell />
            <Button onClick={() => setSheet(true)}>Open sheet</Button>
          </>
        }
      />
      <PhoneHeader
        title="Home"
        actions={
          <>
            <PhoneHeaderButton label="Ask JUTTI.AI">
              <Icon d={ICONS.chat} />
            </PhoneHeaderButton>
            <NotificationBell variant="phone" />
          </>
        }
      />
      <div
        className="jt-only-phone"
        style={{ flexDirection: 'column', gap: 8, marginTop: -6 }}
      >
        <PillRow label="Location">
          {LOCS.map((l) => (
            <Pill key={l} pressed={l === loc} onClick={() => setLoc(l)}>
              {l}
            </Pill>
          ))}
        </PillRow>
        <DateRangePicker value={range} onChange={setRange} />
      </div>
      <BriefingSlab
        ariaLabel="Morning briefing"
        eyebrow="Morning briefing · 6:02 AM"
        title={
          <>
            Sales up 6.2%. Downtown food cost is{' '}
            <SlabHighlight>drifting up.</SlabHighlight>
          </>
        }
        body="Chicken thigh from Sysco rose 18% this month. Restaurant Depot lists it at $2.89/lb vs $3.41/lb, about $410 a week across 3 locations."
        actions={
          <>
            <Link to="/assistant">Ask JUTTI.AI why</Link>
            <SlabButton>See the evidence</SlabButton>
          </>
        }
      />
      <KpiGrid>
        <KpiTile
          label="Net sales"
          source="POS"
          value="$84,210"
          delta="+6.2%"
          tone="good"
          spark="M2 18 L13 16 L24 17 L35 12 L46 13 L57 8 L70 5"
          delay={0.35}
        />
        <KpiTile
          label="Covers"
          source="POS"
          value="3,412"
          delta="+3.1%"
          tone="good"
          spark="M2 16 L13 17 L24 14 L35 15 L46 11 L57 10 L70 8"
          delay={0.41}
        />
        <KpiTile
          label="Avg check"
          source="POS"
          value="$24.68"
          delta="+2.9%"
          tone="good"
          spark="M2 15 L13 14 L24 15 L35 12 L46 12 L57 9 L70 9"
          delay={0.47}
        />
        <KpiTile
          label="Food cost"
          source="POS+QB"
          value="31.4%"
          delta="+1.8 pts"
          tone="bad"
          spark="M2 17 L13 16 L24 13 L35 13 L46 10 L57 8 L70 5"
          delay={0.53}
        />
        <KpiTile
          label="Labor"
          source="QB"
          value="28.9%"
          delta="−0.6 pts"
          tone="good"
          spark="M2 7 L13 9 L24 8 L35 11 L46 12 L57 13 L70 15"
          delay={0.59}
        />
      </KpiGrid>
      <Panel
        title="Locations this week"
        actions={<span>Targets: food cost 31% · labor 29%</span>}
      >
        <div className="jt-only-desk jt-table-wrap">
          <table className="jt-table">
            <thead>
              <tr>
                <th>Location</th>
                <th style={{ textAlign: 'right' }}>Net sales</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td style={{ fontWeight: 700 }}>Downtown</td>
                <td className="jt-num">$36,940</td>
              </tr>
              <tr>
                <td style={{ fontWeight: 700 }}>Mission</td>
                <td className="jt-num">$27,115</td>
              </tr>
            </tbody>
          </table>
        </div>
        <StackedList label="Locations this week">
          <StackedRow>
            <strong>Downtown</strong>
            <span>$36,940</span>
          </StackedRow>
          <StackedRow>
            <strong>Mission</strong>
            <span>$27,115</span>
          </StackedRow>
        </StackedList>
        <RecommendationCard
          eyebrow="Recommendation · Analyst"
          impact="saves ~$410/wk"
          title="Buy chicken thigh from Restaurant Depot"
          sources={['Invoices · QuickBooks', 'Sales mix · POS']}
          primary={{ label: 'Approve', onClick: () => undefined }}
          secondary={{ label: 'Ask more', onClick: () => undefined }}
          dismiss={{ label: 'Dismiss', onClick: () => undefined }}
        >
          Restaurant Depot $2.89/lb vs Sysco $3.41/lb.
        </RecommendationCard>
      </Panel>
      <Sheet
        open={sheet}
        onClose={() => setSheet(false)}
        title="Chicken thigh"
        subtitle="Ingredient #12 · Protein · Downtown"
        footer={
          <Button variant="white" onClick={() => setSheet(false)}>
            Done
          </Button>
        }
      >
        <SheetModule>40 lb on hand</SheetModule>
      </Sheet>
    </>
  );
}
