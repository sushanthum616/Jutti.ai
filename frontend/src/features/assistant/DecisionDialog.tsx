import { useEffect, useRef, useLayoutEffect } from 'react';
import { isAgentDemo } from '../../services/apiClient';
import type { DecisionState } from './useDecision';

const TITLES = {
  approved: 'Approve recommendation',
  modified: 'Modify recommendation',
  dismissed: 'Dismiss recommendation',
} as const;

/** Confirmation before any decision is recorded (same rules as the previous page). */
export function DecisionDialog({ decision }: { decision: DecisionState }) {
  const { target, saving } = decision;
  const firstRef = useRef<HTMLButtonElement>(null);
  const closeRef = useRef(decision.close);
  useLayoutEffect(() => {
    closeRef.current = decision.close;
  });

  useEffect(() => {
    if (!target) return;
    const opener = document.activeElement as HTMLElement | null;
    firstRef.current?.focus();
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') closeRef.current();
    }
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      opener?.focus?.();
    };
  }, [target]);

  if (!target) return null;
  const modified = target.status === 'modified';
  return (
    <div
      className="jt-ask-overlay"
      onClick={(event) => {
        if (event.target === event.currentTarget) decision.close();
      }}
    >
      <div
        className="jt-ask-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="jt-ask-decision-title"
      >
        <h2 id="jt-ask-decision-title" className="jt-ask-dialog__title">
          {TITLES[target.status]}
        </h2>
        <form
          className="jt-ask-dialog__form"
          onSubmit={(event) => void decision.save(event)}
        >
          <p className="jt-ask-dialog__subject">
            {target.recommendation.title}
          </p>
          {modified && (
            <label className="jt-ask-dialog__field">
              Proposed quantity ({target.recommendation.unit})
              <input
                type="number"
                min="0.01"
                step="0.01"
                required
                value={decision.quantity}
                onChange={(event) => decision.setQuantity(event.target.value)}
              />
            </label>
          )}
          <label className="jt-ask-dialog__field">
            Manager note {modified ? '(required)' : '(optional)'}
            <textarea
              value={decision.note}
              maxLength={500}
              required={modified}
              rows={3}
              placeholder="Add context for this decision…"
              onChange={(event) => decision.setNote(event.target.value)}
            />
          </label>
          <p className="jt-ask-dialog__info">
            {isAgentDemo
              ? 'This records a demo decision only. It will not place an order, change stock, or persist to the database.'
              : 'This submits your decision to the backend. It does not directly place a supplier order.'}
            {modified &&
              ' The original cost estimate is not a quote for the revised quantity.'}
          </p>
          {decision.error && (
            <p role="alert" className="jt-ask-error">
              {decision.error}
            </p>
          )}
          <div className="jt-ask-dialog__actions">
            <button
              ref={firstRef}
              type="button"
              className="jt-ask-btn jt-ask-btn--pill"
              disabled={saving}
              onClick={decision.close}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="jt-ask-btn jt-ask-btn--gloss"
              disabled={saving}
            >
              {saving ? 'Saving…' : 'Confirm decision'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
