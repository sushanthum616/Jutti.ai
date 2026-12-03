import { useState, type CSSProperties } from 'react';
import { CHECK, Mark, PathIcon } from '../Mark';

/** Agent identities (design: GOLD / SAGE / AMBER) and their icons. */
const AGENT_ICON = {
  orch: 'M14 4v10.5a4.5 4.5 0 0 1-9 0M19 17.6a.6.6 0 1 0 0 1.2a.6.6 0 1 0 0-1.2',
  inv: 'M3 7l9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10',
  ana: 'M3 17l6-6 4 4 8-8M15 7h6v6',
} as const;
type AgentKey = keyof typeof AGENT_ICON;
const AGENT_COLORS: Record<AgentKey, { bg: string; fg: string }> = {
  orch: { bg: '#111114', fg: '#F3C969' },
  inv: { bg: '#2F5D3E', fg: '#FFFFFF' },
  ana: { bg: '#8A4A0B', fg: '#FFFFFF' },
};

const MARQUEE: ReadonlyArray<readonly [string, AgentKey]> = [
  ['Why is food cost up?', 'ana'],
  ['What runs out before Friday?', 'inv'],
  ['Summarize last week', 'orch'],
  ['Best labor % by location?', 'ana'],
  ['Is Sysco still cheapest?', 'inv'],
  ['When is Saturday busiest?', 'ana'],
];

/** "Example questions" marquee; the list is doubled for a seamless loop (copy hidden from AT). */
export function QuestionMarquee() {
  const items = [...MARQUEE, ...MARQUEE];
  return (
    <section aria-label="Example questions" className="jt-marq jtl-marq">
      <div className="jt-row jtl-marq__row">
        {items.map(([q, who], i) => (
          <span
            key={i}
            aria-hidden={i >= MARQUEE.length}
            className="jtl-marq__item jtl-frost"
          >
            <span
              className="jtl-marq__icon"
              style={{ background: AGENT_COLORS[who].bg }}
            >
              <svg
                width="13"
                height="13"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <path
                  d={AGENT_ICON[who]}
                  fill="none"
                  stroke={AGENT_COLORS[who].fg}
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </span>
            {q}
          </span>
        ))}
      </div>
    </section>
  );
}

type Crew = {
  name: string;
  full?: string;
  key: AgentKey;
  job: string;
  tools: string[];
  rec?: [string, string];
};
const CREW: Crew[] = [
  {
    name: 'Orchestrator',
    key: 'orch',
    job: 'Reads your question, picks the specialists, and writes one sourced answer.',
    tools: ['load_skill()', 'search_restaurant_docs()', 'get_reviews()'],
  },
  {
    name: 'Inventory',
    key: 'inv',
    job: 'Watches stock, invoices and supplier prices.',
    tools: ['get_stock_levels()', 'check_forecast_shortages()', 'web_search()'],
    rec: ['Order 120 lb of chicken thigh by Thursday', 'avoids a stockout'],
  },
  {
    name: 'Analyst',
    key: 'ana',
    job: 'Finds why numbers moved and what to change.',
    tools: ['compare_sales()', 'get_top_dishes()', 'get_demand_forecast()'],
    rec: ['Raise the salmon bowl by $1', '~+$310/wk margin'],
  },
];
const INV_ROWS: ReadonlyArray<readonly [string, number, string, string]> = [
  ['Chicken thigh', 2, '#C42F2F', '#FDECEC'],
  ['Romaine', 2, '#A35F00', '#FDF3E2'],
  ['Fryer oil', 3, '#3A3B40', '#EDEDF0'],
  ['Salmon', 6, '#3A3B40', '#EDEDF0'],
];
const ANA_ROWS: ReadonlyArray<readonly [string, number]> = [
  ['Chicken sandwich', 35.3],
  ['Salmon bowl', 35.0],
  ['Burger', 29.1],
  ['Caesar salad', 24.6],
];
const FOOD_COST_TARGET = 30;
const barDelay = (i: number) => `${(0.15 + i * 0.1).toFixed(2)}s`;

function OrchestratorPreview() {
  return (
    <div className="jtl-crew__chat">
      <div className="jtl-crew__q jtl-gloss">
        Why is food cost up at Downtown?
      </div>
      <div className="jtl-crew__route">
        <span className="jtl-crew__mark jtl-gloss">
          <Mark size={12} />
        </span>
        Routed to
        <span className="jtl-route-chip is-inv">Inventory</span>
        <span className="jtl-route-chip is-ana">Analyst</span>
      </div>
      <div className="jtl-crew__answer jtl-tile">
        <span className="jtl-crew__answer-t">
          Food cost rose to 33.8%. Chicken thigh is up 18%, and your top
          sandwich sells 14% more.
        </span>
        <span className="jtl-crew__srcs">
          <span className="jtl-src">Invoices · QuickBooks</span>
          <span className="jtl-src">Sales · POS</span>
        </span>
      </div>
    </div>
  );
}

function InventoryPreview() {
  return (
    <div className="jtl-crew__table">
      <span className="jtl-mono-head">DAYS OF STOCK LEFT · DOWNTOWN</span>
      {INV_ROWS.map(([name, days, fg, bg], i) => (
        <div key={name} className="jtl-inv-row">
          <span className="jtl-strong">{name}</span>
          <span className="jtl-bar-track">
            <span
              style={{
                width: `${Math.round((days / 7) * 100)}%`,
                animationDelay: barDelay(i),
              }}
            />
          </span>
          <span className="jtl-days-chip" style={{ color: fg, background: bg }}>
            {days} days
          </span>
        </div>
      ))}
    </div>
  );
}

function AnalystPreview() {
  return (
    <div className="jtl-crew__table">
      <span className="jtl-mono-head">FOOD COST BY DISH · TARGET 30%</span>
      {ANA_ROWS.map(([name, p], i) => (
        <div
          key={name}
          className={
            p > FOOD_COST_TARGET ? 'jtl-ana-row is-over' : 'jtl-ana-row'
          }
        >
          <span className="jtl-strong">{name}</span>
          <span className="jtl-bar-track has-target">
            <span
              style={{
                width: `${Math.round((p / 40) * 100)}%`,
                animationDelay: barDelay(i),
              }}
            />
            <i aria-hidden="true" />
          </span>
          <span className="jtl-ana-pct">{p.toFixed(1)}%</span>
        </div>
      ))}
    </div>
  );
}

/** "Three specialists. One answer." switcher with a sliding glossy indicator. */
export function AgentCrew() {
  const [ag, setAg] = useState(0);
  const [approved, setApproved] = useState<Record<number, boolean>>({});
  const crew = CREW[ag];
  const colors = AGENT_COLORS[crew.key];
  const ok = !!approved[ag];
  return (
    <section
      id="crew"
      aria-labelledby="jt-crew"
      className="jt-reveal jtl-section"
    >
      <h2 id="jt-crew" className="jt-pophead jtl-h2">
        Three specialists. One answer.
      </h2>
      <div
        role="group"
        aria-label="Choose a specialist"
        className="jtl-agents jtl-frost"
      >
        <span
          aria-hidden="true"
          className="jtl-agents__ind jtl-gloss"
          style={{ '--idx': ag } as CSSProperties}
        />
        {CREW.map((a, i) => (
          <button
            key={a.name}
            type="button"
            aria-pressed={i === ag}
            onClick={() => setAg(i)}
            className={i === ag ? 'jtl-agent-tab is-active' : 'jtl-agent-tab'}
          >
            <span
              className="jtl-agent-tab__icon"
              style={{ background: AGENT_COLORS[a.key].bg }}
            >
              <svg
                width="13"
                height="13"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <path
                  d={AGENT_ICON[a.key]}
                  fill="none"
                  stroke={AGENT_COLORS[a.key].fg}
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </span>
            {a.name}
          </button>
        ))}
      </div>

      <div className="jtl-crew jtl-frost">
        <div className="jtl-crew__info">
          <span className="jtl-crew__badge" style={{ background: colors.bg }}>
            <svg width="28" height="28" viewBox="0 0 24 24" aria-hidden="true">
              <path
                d={AGENT_ICON[crew.key]}
                fill="none"
                stroke={colors.fg}
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <h3 className="jtl-crew__name">{crew.full ?? crew.name}</h3>
          <p className="jtl-crew__job">{crew.job}</p>
          <div className="jtl-crew__tools">
            {crew.tools.map((t) => (
              <span key={t} className="jtl-tool jtl-inner">
                {t}
              </span>
            ))}
          </div>
        </div>
        <div className="jtl-crew__preview jtl-thick">
          {ag === 0 && <OrchestratorPreview />}
          {ag === 1 && <InventoryPreview />}
          {ag === 2 && <AnalystPreview />}
          {crew.rec && (
            <div key={ag} className="jtl-crew__rec jtl-tile">
              <span className="jtl-crew__rec-copy">
                <span className="jtl-kicker">Recommendation</span>
                <span className="jtl-crew__rec-t">{crew.rec[0]}</span>
                <span className="jtl-good-chip">{crew.rec[1]}</span>
              </span>
              <button
                type="button"
                aria-pressed={ok}
                onClick={() => setApproved({ ...approved, [ag]: !ok })}
                className={ok ? 'jtl-approve is-ok' : 'jtl-approve jtl-gloss'}
              >
                {ok ? 'Approved ✓' : 'Approve'}
              </button>
            </div>
          )}
        </div>
      </div>
      <span className="jtl-crew__foot">
        <PathIcon d={CHECK} size={16} stroke="#0B7A54" width={2.4} />
        Agents recommend. You approve.
      </span>
    </section>
  );
}
