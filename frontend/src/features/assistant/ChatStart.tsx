import type { ReactNode } from 'react';
import { Icon, JTile, type IconName } from './icons';
import { isAgentDemo } from '../../services/apiClient';

interface Suggestion {
  q: string;
  icon: IconName;
  tone: 'amber' | 'sage' | 'ink';
}

/** Demo questions hit the scripted fixtures in api.ts; live ones match the agent's tools. */
const SUGGESTIONS: ReadonlyArray<Suggestion> = isAgentDemo
  ? [
      { q: 'Which ingredients are running low?', icon: 'box', tone: 'sage' },
      { q: 'How is profit looking this week?', icon: 'trend', tone: 'amber' },
      { q: 'Are we prepared for Saturday?', icon: 'trend', tone: 'amber' },
      { q: 'What can you answer?', icon: 'logo', tone: 'ink' },
    ]
  : [
      {
        q: 'What were total sales on January 16, 2026?',
        icon: 'trend',
        tone: 'amber',
      },
      {
        q: 'What were completed sales yesterday?',
        icon: 'trend',
        tone: 'amber',
      },
      { q: 'What stock do we have on hand?', icon: 'box', tone: 'sage' },
      {
        q: 'Compare sales this week with last week',
        icon: 'trend',
        tone: 'amber',
      },
    ];

function greeting(hour: number) {
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

interface ChatStartProps {
  busy: boolean;
  onAsk: (question: string) => void;
  composer: ReactNode;
}

/** NewChat.dc.html / MNewChat.dc.html: greeting, briefing, composer, suggestions. */
export function ChatStart({ busy, onAsk, composer }: ChatStartProps) {
  return (
    <div className="jt-ask-start">
      <div className="jt-ask-hero">
        <JTile variant="hero" />
        <h1 className="jt-ask-hero__title">
          {greeting(new Date().getHours())}. What do you want to know?
        </h1>
        <p className="jt-ask-hero__sub">
          {isAgentDemo ? (
            <>
              <span className="jt-ask-only-desk">
                Your sample briefing is ready.{' '}
              </span>
              1 thing needs you today.
            </>
          ) : (
            'Ask about recorded sales and stock. Include dates for a sales report.'
          )}
        </p>
      </div>

      {isAgentDemo && (
        <button
          type="button"
          className="jt-ask-brief"
          disabled={busy}
          onClick={() => onAsk('Which ingredients are running low?')}
        >
          <span className="jt-ask-brief__icon">
            <Icon name="box" size={18} stroke="#FFFFFF" strokeWidth={2} />
          </span>
          <span className="jt-ask-brief__body">
            <span className="jt-ask-brief__meta">
              <strong>Inventory agent</strong>
              <span className="jt-ask-only-desk">started a thread</span>
              <span className="jt-ask-brief__tag">Sample data</span>
            </span>
            <span className="jt-ask-brief__title">
              Mozzarella is below its sample minimum
            </span>
          </span>
          <span className="jt-ask-brief__open jt-ask-only-desk">Open →</span>
          <Icon
            name="chevronRight"
            size={16}
            strokeWidth={2.2}
            className="jt-ask-only-phone-icon"
          />
        </button>
      )}

      <div className="jt-ask-start__composer">{composer}</div>

      <section aria-label="Try asking" className="jt-ask-suggest">
        <span className="jt-ask-section-label">Try asking</span>
        <div className="jt-ask-suggest__grid">
          {SUGGESTIONS.map((s, i) => (
            <button
              key={s.q}
              type="button"
              className="jt-ask-suggest__card"
              style={{ animationDelay: `${0.3 + i * 0.06}s` }}
              disabled={busy}
              onClick={() => onAsk(s.q)}
            >
              <span className={`jt-ask-suggest__icon jt-ask-tone--${s.tone}`}>
                <Icon
                  name={s.icon}
                  size={14}
                  stroke={s.tone === 'ink' ? '#F3C969' : '#FFFFFF'}
                  strokeWidth={2.4}
                />
              </span>
              <span className="jt-ask-suggest__q">{s.q}</span>
            </button>
          ))}
        </div>
      </section>

      <span className="jt-ask-start__foot">
        {isAgentDemo
          ? 'Scripted demo · sample answers, no live AI connection'
          : 'Answers come from the JUTTI.AI agent. Review the evidence before acting.'}
      </span>
    </div>
  );
}
