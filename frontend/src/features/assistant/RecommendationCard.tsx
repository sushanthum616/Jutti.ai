import { isAgentDemo } from '../../services/apiClient';
import { currency } from '../../utils/format';
import type { Decision, Recommendation } from '../../types/contracts';

interface RecommendationCardProps {
  recommendation: Recommendation;
  onDecide: (
    recommendation: Recommendation,
    status: Decision['status'],
  ) => void;
  onAskMore: (question: string) => void;
}

/** Chat.dc.html recommendation card. Every decision goes through a confirmation dialog. */
export function RecommendationCard({
  recommendation,
  onDecide,
  onAskMore,
}: RecommendationCardProps) {
  const pending = recommendation.status === 'pending';
  return (
    <div className="jt-ask-rec">
      <div className="jt-ask-rec__head">
        <span className="jt-ask-rec__eyebrow">Proposed next step</span>
        <span
          className={`jt-ask-rec__status jt-ask-rec__status--${recommendation.status}`}
        >
          {recommendation.status}
        </span>
      </div>
      <h3 className="jt-ask-rec__title">{recommendation.title}</h3>
      <p className="jt-ask-rec__detail">{recommendation.detail}</p>
      <div className="jt-ask-rec__table">
        <div className="jt-ask-rec__cell">
          <span className="jt-ask-rec__label">Suggested quantity</span>
          <span className="jt-ask-rec__value">
            {`${recommendation.suggested_quantity} ${recommendation.unit}`}
          </span>
        </div>
        <div className="jt-ask-rec__cell">
          <span className="jt-ask-rec__label">Original estimate</span>
          <span className="jt-ask-rec__value">
            {currency(recommendation.estimated_cost)}
          </span>
        </div>
      </div>
      {pending ? (
        <div className="jt-ask-rec__actions">
          <button
            type="button"
            className="jt-ask-btn jt-ask-btn--gloss"
            onClick={() => onDecide(recommendation, 'approved')}
          >
            Approve
          </button>
          <button
            type="button"
            className="jt-ask-btn jt-ask-btn--pill"
            onClick={() => onDecide(recommendation, 'modified')}
          >
            Modify
          </button>
          <button
            type="button"
            className="jt-ask-btn jt-ask-btn--pill"
            onClick={() =>
              onAskMore(`Tell me more about “${recommendation.title}”.`)
            }
          >
            Ask more
          </button>
          <button
            type="button"
            className="jt-ask-btn jt-ask-btn--text"
            onClick={() => onDecide(recommendation, 'dismissed')}
          >
            Dismiss
          </button>
        </div>
      ) : (
        <p className="jt-ask-rec__done" role="status">
          {isAgentDemo
            ? 'Demo decision recorded. No purchase was placed.'
            : 'Decision recorded by the service.'}
          {recommendation.decision_note &&
            ` Note: ${recommendation.decision_note}`}
        </p>
      )}
    </div>
  );
}
