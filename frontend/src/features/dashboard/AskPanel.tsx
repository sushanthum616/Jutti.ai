import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Icon, ICONS, RecommendationCard } from '../../jutti/app';
import { AskForm } from './AskForm';
import { assistantHref } from './model';
import './ask-panel.css';

/*
 * DaylightGlass "Ask JUTTI.AI" side panel. The dashboard never calls the agent itself:
 * every question goes to /assistant?question=… where the real stream runs.
 * Demo mode also shows the design's sample exchange (clearly sample content).
 */

const AGENTS = [
  { name: 'Orchestrator', d: ICONS.logo, color: '#111114', icon: '#F3C969' },
  { name: 'Inventory', d: ICONS.box, color: '#2F5D3E', icon: '#FFFFFF' },
  { name: 'Analyst', d: ICONS.trend, color: '#8A4A0B', icon: '#FFFFFF' },
] as const;

const SAMPLE_QUESTION = 'Why is food cost up at Downtown this week?';

const SAMPLE_STEPS = [
  {
    agent: 'Orchestrator',
    color: '#F3C969',
    title: 'Split the question: stock & prices, then sales mix',
    tool: 'plan()',
    at: 0.7,
    done: 1.2,
  },
  {
    agent: 'Inventory agent',
    color: '#2F5D3E',
    title: 'Read 42 invoices and compared 3 suppliers',
    tool: 'get_invoices() · compare_prices()',
    at: 1.2,
    done: 2.1,
  },
  {
    agent: 'Analyst',
    color: '#8A4A0B',
    title: 'Pulled 4 weeks of sales mix and item food cost',
    tool: 'food_cost_by_item()',
    at: 1.8,
    done: 2.8,
  },
  {
    agent: 'Orchestrator',
    color: '#F3C969',
    title: 'Combined findings into one answer',
    tool: 'summarize()',
    at: 2.8,
    done: 3.3,
  },
] as const;

const SEND_PATH = 'M12 19V5M5 12l7-7 7 7';
const CHECK_PATH = 'M5 12.5l4.5 4.5L19 7';

function SampleExchange() {
  const navigate = useNavigate();
  const [dismissed, setDismissed] = useState(false);
  return (
    <>
      <div className="jt-askpanel__bubble">{SAMPLE_QUESTION}</div>
      <ol className="jt-askpanel__steps" aria-label="Sample agent steps">
        <span className="jt-askpanel__rail" aria-hidden="true" />
        <span
          className="jt-askpanel__rail jt-askpanel__rail--fill"
          aria-hidden="true"
        />
        {SAMPLE_STEPS.map((s, i) => (
          <li
            key={i}
            className="jt-askpanel__step"
            style={{ animationDelay: `${s.at}s` }}
          >
            <span
              className="jt-askpanel__check"
              style={{ animationDelay: `${s.done}s` }}
            >
              <Icon
                d={CHECK_PATH}
                size={12}
                strokeWidth={3.4}
                color="#F3C969"
              />
            </span>
            <span className="jt-askpanel__step-text">
              <span className="jt-askpanel__agent">
                <span
                  className="jt-askpanel__agent-dot"
                  style={{ background: s.color }}
                />
                {s.agent}
              </span>
              <span className="jt-askpanel__step-title">{s.title}</span>
              <span className="jt-askpanel__tool">{s.tool}</span>
            </span>
          </li>
        ))}
      </ol>
      <div className="jt-askpanel__answer">
        <p className="jt-askpanel__p">
          Downtown’s food cost rose from <strong>32.0%</strong> to{' '}
          <strong className="jt-askpanel__bad">33.8%</strong> this week. Two
          things drove it:
        </p>
        <ol className="jt-askpanel__list">
          <li>
            Chicken thigh price up <strong>18%</strong> on 4 Sysco invoices.
          </li>
          <li>
            Fried chicken sandwich sales up <strong>14%</strong>, your
            highest-cost item.
          </li>
        </ol>
        {dismissed ? null : (
          <RecommendationCard
            className="jt-askpanel__rec"
            eyebrow="Recommendation · Analyst"
            impact="saves ~$410/wk"
            title="Buy chicken thigh from Restaurant Depot"
            sources={['Invoices · QuickBooks', 'Sales mix · POS']}
            primary={{
              label: 'Ask more',
              onClick: () =>
                navigate(
                  assistantHref(
                    'Should I buy chicken thigh from Restaurant Depot instead of Sysco?',
                  ),
                ),
            }}
            dismiss={{ label: 'Dismiss', onClick: () => setDismissed(true) }}
          >
            <PriceBar
              name="Restaurant Depot"
              width="84.7%"
              good
              price="$2.89/lb"
            />
            <PriceBar name="Sysco" width="100%" price="$3.41/lb" />
          </RecommendationCard>
        )}
      </div>
    </>
  );
}

function PriceBar({
  name,
  width,
  price,
  good = false,
}: {
  name: string;
  width: string;
  price: string;
  good?: boolean;
}) {
  return (
    <div className="jt-askpanel__bar-row">
      <span className="jt-askpanel__bar-name">{name}</span>
      <span className="jt-askpanel__bar-track">
        <span
          className={
            good
              ? 'jt-askpanel__bar jt-askpanel__bar--good'
              : 'jt-askpanel__bar'
          }
          style={{ width }}
        />
      </span>
      <span className="jt-askpanel__bar-price">{price}</span>
    </div>
  );
}

export function AskPanel({ sample }: { sample: boolean }) {
  return (
    <aside className="jt-askpanel mg" aria-label="Ask JUTTI.AI">
      <div className="jt-askpanel__head">
        <h2 className="jt-askpanel__title">Ask JUTTI.AI</h2>
        <div className="jt-askpanel__head-actions">
          <Link to="/assistant" className="jt-askpanel__history">
            History
          </Link>
          <Link to="/assistant" className="jt-askpanel__new">
            New chat
          </Link>
        </div>
      </div>
      <ul className="jt-askpanel__agents" aria-label="Agents">
        {AGENTS.map((a) => (
          <li key={a.name} className="jt-askpanel__agent-chip">
            <span
              className="jt-askpanel__agent-icon"
              style={{ background: a.color }}
            >
              <Icon d={a.d} size={11} strokeWidth={2.6} color={a.icon} />
            </span>
            {a.name}
          </li>
        ))}
      </ul>
      {sample ? (
        <SampleExchange />
      ) : (
        <p className="jt-askpanel__intro">
          Ask about your sales, stock and costs. JUTTI.AI opens the question in
          a chat and shows the records behind every answer.
        </p>
      )}
      <AskForm
        className="jt-askpanel__composer"
        fieldClassName="jt-askpanel__field"
        inputClassName="jt-askpanel__input"
        label="Message JUTTI.AI"
        placeholder="Ask about sales, stock, costs…"
      >
        <div className="jt-askpanel__tools">
          <span className="jt-askpanel__hint">Opens in a new chat</span>
          <button type="submit" className="jt-askpanel__send" aria-label="Send">
            <Icon d={SEND_PATH} size={17} strokeWidth={2.2} />
          </button>
        </div>
      </AskForm>
    </aside>
  );
}
