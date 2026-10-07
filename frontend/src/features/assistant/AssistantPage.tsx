import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowUpRight,
  Check,
  CheckCircle2,
  ChevronRight,
  Clock3,
  LoaderCircle,
  MessageSquare,
  Package,
  Send,
  Sparkles,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import { askAssistant, decide } from './api';
import { Badge, Modal, PageHeading, StatusBadge } from '../../components/UI';
import { isAgentDemo as isDemo } from '../../services/apiClient';
import { useRestaurant } from '../../app/restaurantContext';
import { currency } from '../../utils/format';
import type {
  AssistantResponse,
  Decision,
  Recommendation,
} from '../../types/contracts';
type Entry = { question: string; response: AssistantResponse };
export default function AssistantPage() {
  const { restaurant } = useRestaurant();
  const [params] = useSearchParams();
  const [input, setInput] = useState(params.get('question') ?? '');
  const [history, setHistory] = useState<Entry[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [decisionTarget, setDecisionTarget] = useState<{
    recommendation: Recommendation;
    status: Decision['status'];
  } | null>(null);
  const [quantity, setQuantity] = useState('10');
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [decisionError, setDecisionError] = useState('');
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      abortRef.current?.abort();
    };
  }, []);
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [history, busy]);
  async function submit(e?: FormEvent, question = input) {
    e?.preventDefault();
    if (!question.trim() || busy) return;
    const q = question.trim();
    setInput(q);
    setBusy(true);
    setError('');
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const response = await askAssistant(q, controller.signal);
      if (mounted.current) {
        setHistory((h) => [...h, { question: q, response }]);
        setInput('');
      }
    } catch (err) {
      if (mounted.current)
        setError(
          err instanceof Error
            ? err.message
            : 'The assistant could not respond.',
        );
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  function openDecision(
    recommendation: Recommendation,
    status: Decision['status'],
  ) {
    setDecisionTarget({ recommendation, status });
    setQuantity(String(recommendation.suggested_quantity));
    setNote('');
    setDecisionError('');
  }
  async function saveDecision(e: FormEvent) {
    e.preventDefault();
    if (!decisionTarget || saving) return;
    if (
      decisionTarget.status === 'modified' &&
      (!Number.isFinite(Number(quantity)) || Number(quantity) <= 0)
    ) {
      setDecisionError('Enter a quantity greater than zero.');
      return;
    }
    setSaving(true);
    setDecisionError('');
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const result = await decide(
        decisionTarget.recommendation.id,
        {
          status: decisionTarget.status,
          note,
          quantity:
            decisionTarget.status === 'modified' ? Number(quantity) : undefined,
        },
        controller.signal,
      );
      if (mounted.current) {
        setHistory((h) =>
          h.map((entry) =>
            entry.response.recommendation?.id === result.id
              ? {
                  ...entry,
                  response: { ...entry.response, recommendation: result },
                }
              : entry,
          ),
        );
        setDecisionTarget(null);
      }
    } catch (err) {
      if (mounted.current)
        setDecisionError(
          err instanceof Error ? err.message : 'Unable to record the decision.',
        );
    } finally {
      if (mounted.current) setSaving(false);
    }
  }
  return (
    <>
      <PageHeading
        eyebrow="A THOUGHTFUL SECOND PAIR OF EYES"
        title="Ask a question. Find your next step."
        description={
          isDemo
            ? 'Bring your inventory, finances, and forecasts into one conversation.'
            : 'Ask about completed sales and saved ingredient stock. Review the evidence before acting.'
        }
        action={
          <Badge tone="coral">
            {isDemo ? 'Scripted demo' : 'Manager assistant'}
          </Badge>
        }
      />
      {!isDemo && (
        <div
          className="info-box"
          role="note"
          aria-label="Assistant restaurant scope"
        >
          <p>
            {restaurant
              ? `Dashboard selection: ${restaurant.name} (#${restaurant.id}).`
              : 'No restaurant selected in the live dashboard.'}
          </p>
          <p>
            The Assistant uses its server-configured restaurant. Dashboard
            selection does not change that scope. Confirm the configuration
            matches before comparing answers.
          </p>
          <Link className="text-link" to="/dashboard/live">
            Open live dashboard
          </Link>
        </div>
      )}
      <div className="assistant-layout">
        <section
          className="conversation-panel"
          aria-label="Assistant conversation"
        >
          <div className="conversation-heading">
            <span className="assistant-avatar">
              <Sparkles size={18} />
            </span>
            <div>
              <strong>RestroPilot assistant</strong>
              <small>
                {isDemo
                  ? 'Sample answers · no live AI connection'
                  : 'Grounded in your restaurant’s services'}
              </small>
            </div>
            <Badge tone="success">Read-only by default</Badge>
          </div>
          <div className="conversation-body">
            {!history.length && !busy && (
              <div className="assistant-welcome">
                <span className="welcome-spark">
                  <Sparkles size={30} />
                </span>
                <h2>What’s on your mind?</h2>
                <p>
                  Start with the big picture, or get into the details.
                  <br />
                  Your next good decision is a question away.
                </p>
                <div className="prompt-cards">
                  {(isDemo
                    ? [
                        {
                          icon: TrendingUp,
                          q: 'Are we prepared for Saturday?',
                          label: 'Plan the weekend',
                        },
                        {
                          icon: Package,
                          q: 'Which ingredients are running low?',
                          label: 'Check your stock',
                        },
                        {
                          icon: Wallet,
                          q: 'How is profit looking this week?',
                          label: 'Understand your finances',
                        },
                      ]
                    : [
                        {
                          icon: Wallet,
                          q: 'What were completed sales yesterday?',
                          label: 'Review completed sales',
                        },
                        {
                          icon: Package,
                          q: 'What stock do we have on hand?',
                          label: 'Review saved stock',
                        },
                      ]
                  ).map((p) => (
                    <button
                      key={p.q}
                      onClick={() => void submit(undefined, p.q)}
                    >
                      <p.icon size={19} />
                      <strong>{p.label}</strong>
                      <span>{p.q}</span>
                      <ArrowUpRight size={15} />
                    </button>
                  ))}
                </div>
              </div>
            )}
            {history.map((entry) => (
              <div key={entry.response.run_id} className="conversation-turn">
                <div className="user-message">
                  <span>You</span>
                  <p>{entry.question}</p>
                </div>
                <div className="assistant-message">
                  <span className="assistant-avatar">
                    <Sparkles size={16} />
                  </span>
                  <div className="assistant-message-content">
                    <strong>
                      RestroPilot{' '}
                      <small>{isDemo ? 'DEMO RESPONSE' : 'RESPONSE'}</small>
                    </strong>
                    <p>{entry.response.answer}</p>
                    {entry.response.evidence.length > 0 && (
                      <div className="evidence-block">
                        <span className="eyebrow">
                          THE EVIDENCE BEHIND THE ANSWER
                        </span>
                        {entry.response.evidence.map((e) => (
                          <Link key={`${e.tool}-${e.label}`} to={e.href}>
                            <CheckCircle2 size={15} />
                            <span>
                              <small>{e.label}</small>
                              <strong>{e.value}</strong>
                            </span>
                            <ArrowUpRight size={15} />
                          </Link>
                        ))}
                      </div>
                    )}
                    {entry.response.recommendation && (
                      <div className="recommendation">
                        <div className="recommendation-title">
                          <span className="eyebrow">PROPOSED NEXT STEP</span>
                          <StatusBadge
                            status={entry.response.recommendation.status}
                          />
                        </div>
                        <h3>{entry.response.recommendation.title}</h3>
                        <p>{entry.response.recommendation.detail}</p>
                        <div className="recommendation-amount">
                          <strong>
                            {entry.response.recommendation.suggested_quantity}{' '}
                            {entry.response.recommendation.unit}
                          </strong>
                          <span>
                            Original estimate{' '}
                            {currency(
                              entry.response.recommendation.estimated_cost,
                            )}
                          </span>
                        </div>
                        {entry.response.recommendation.status === 'pending' ? (
                          <div className="recommendation-actions">
                            <button
                              className="button primary small"
                              onClick={() =>
                                openDecision(
                                  entry.response.recommendation!,
                                  'approved',
                                )
                              }
                            >
                              <Check size={14} />
                              Approve
                            </button>
                            <button
                              className="button small"
                              onClick={() =>
                                openDecision(
                                  entry.response.recommendation!,
                                  'modified',
                                )
                              }
                            >
                              Modify
                            </button>
                            <button
                              className="text-button"
                              onClick={() =>
                                openDecision(
                                  entry.response.recommendation!,
                                  'dismissed',
                                )
                              }
                            >
                              Dismiss
                            </button>
                          </div>
                        ) : (
                          <div className="decision-confirmation">
                            <CheckCircle2 size={16} />
                            <span>
                              {isDemo
                                ? 'Demo decision recorded. No purchase was placed.'
                                : 'Decision recorded by the service.'}
                              {entry.response.recommendation.decision_note &&
                                ` Note: ${entry.response.recommendation.decision_note}`}
                            </span>
                          </div>
                        )}
                      </div>
                    )}
                    <details className="tool-activity">
                      <summary>
                        <Clock3 size={13} />
                        View {isDemo ? 'sample ' : ''}tool activity
                      </summary>
                      {entry.response.evidence.map((e) => (
                        <div key={`${e.tool}-${e.label}`}>
                          <CheckCircle2 size={13} />
                          <code>{e.tool}</code>
                          <span>{isDemo ? 'Fixture' : 'Completed'}</span>
                        </div>
                      ))}
                      <p>
                        Run {entry.response.run_id} ·{' '}
                        {new Date(
                          entry.response.generated_at,
                        ).toLocaleTimeString()}
                      </p>
                    </details>
                  </div>
                </div>
              </div>
            ))}
            {busy && (
              <div className="assistant-thinking" role="status">
                <LoaderCircle className="spin" size={18} />
                {isDemo
                  ? 'Loading a sample response…'
                  : 'Waiting for the manager agent… This can take up to 90 seconds.'}
              </div>
            )}
            {busy && !isDemo && (
              <button
                className="button small"
                type="button"
                onClick={() => abortRef.current?.abort()}
              >
                Cancel request
              </button>
            )}
            {error && (
              <div className="inline-error" role="alert">
                {error} Your question is preserved; try sending again.
              </div>
            )}
            <div ref={endRef} />
          </div>
          <form className="composer" onSubmit={(e) => void submit(e)}>
            <label className="sr-only" htmlFor="assistant-question">
              Your question
            </label>
            <textarea
              id="assistant-question"
              placeholder="Ask about your restaurant…"
              value={input}
              maxLength={2000}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  void submit();
                }
              }}
              rows={2}
            />
            <button
              className="send-button"
              aria-label="Send question"
              disabled={busy || !input.trim()}
            >
              <Send size={18} />
            </button>
            <div className="composer-caption">
              <span>
                {isDemo
                  ? 'Demo responses are scripted. Decisions last only on this page.'
                  : 'Review supporting evidence before acting.'}
              </span>
              <span>↵ Send · Shift ↵ New line</span>
            </div>
          </form>
        </section>
        <aside className="assistant-sidebar">
          <div className="assistant-context">
            <span className="eyebrow">CONNECTED EXPERTISE</span>
            <h3>
              {isDemo
                ? 'One conversation. Three perspectives.'
                : 'Live sales and saved stock.'}
            </h3>
            {(isDemo
              ? [
                  {
                    icon: Package,
                    title: 'Inventory',
                    desc: 'Stock, usage & shortages',
                  },
                  {
                    icon: Wallet,
                    title: 'Finance',
                    desc: 'Revenue, costs & profit',
                  },
                  {
                    icon: TrendingUp,
                    title: 'Forecast',
                    desc: 'Demand & ingredient needs',
                  },
                ]
              : [
                  {
                    icon: Package,
                    title: 'Inventory',
                    desc: 'Saved quantities and missing balances',
                  },
                  {
                    icon: Wallet,
                    title: 'Sales',
                    desc: 'Completed orders and recorded revenue',
                  },
                ]
            ).map((x) => (
              <div className="expert" key={x.title}>
                <span>
                  <x.icon size={18} />
                </span>
                <div>
                  <strong>{x.title}</strong>
                  <small>{x.desc}</small>
                </div>
              </div>
            ))}
          </div>
          <div className="assistant-note">
            <MessageSquare size={20} />
            <h3>You stay in control.</h3>
            <p>
              {isDemo
                ? 'The assistant recommends. You review the evidence and decide what happens next.'
                : 'The live Assistant reads records. It does not place orders or change inventory. Profit and forecasts are not available from these tools.'}
            </p>
            <Link to={isDemo ? '/forecast' : '/dashboard/live'}>
              {isDemo ? 'Explore your forecast' : 'Review live sales'}{' '}
              <ChevronRight size={14} />
            </Link>
          </div>
        </aside>
      </div>
      {decisionTarget && (
        <Modal
          title={
            decisionTarget.status === 'approved'
              ? 'Approve recommendation'
              : decisionTarget.status === 'modified'
                ? 'Modify recommendation'
                : 'Dismiss recommendation'
          }
          onClose={() => {
            if (!saving) setDecisionTarget(null);
          }}
        >
          <form
            className="decision-form"
            onSubmit={(e) => void saveDecision(e)}
          >
            <p>{decisionTarget.recommendation.title}</p>
            {decisionTarget.status === 'modified' && (
              <label>
                Proposed quantity ({decisionTarget.recommendation.unit})
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  required
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                />
              </label>
            )}
            <label>
              Manager note{' '}
              {decisionTarget.status === 'modified'
                ? '(required)'
                : '(optional)'}
              <textarea
                value={note}
                maxLength={500}
                required={decisionTarget.status === 'modified'}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Add context for this decision…"
                rows={3}
              />
            </label>
            <div className="info-box">
              {isDemo
                ? 'This records a demo decision only. It will not place an order, change stock, or persist to the database.'
                : 'This submits your decision to the backend. It does not directly place a supplier order.'}
              {decisionTarget.status === 'modified' &&
                ' The original cost estimate is not a quote for the revised quantity.'}
            </div>
            {decisionError && (
              <p role="alert" className="inline-error">
                {decisionError}
              </p>
            )}
            <div className="modal-actions">
              <button
                type="button"
                className="button"
                disabled={saving}
                onClick={() => setDecisionTarget(null)}
              >
                Cancel
              </button>
              <button className="button primary" disabled={saving}>
                {saving ? 'Saving…' : 'Confirm decision'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
