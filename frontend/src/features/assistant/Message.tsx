import { Fragment, useState } from 'react';
import { boldSegments, plainAnswer } from './answerText';
import { Icon, JTile } from './icons';
import { LiveProgress, StepsSummary } from './AgentProgress';
import { RecommendationCard } from './RecommendationCard';
import { isAgentDemo } from '../../services/apiClient';
import type {
  AssistantResponse,
  Decision,
  Recommendation,
} from '../../types/contracts';

type AnsweredBy = AssistantResponse['answered_by'];
import type { Entry, Pending } from './useAssistantChat';

const WORD_STEP_S = 0.045;
const MAX_WORD_DELAY_S = 2.5;

/** Who wrote the reply: the local model normally, the cloud one only as a fallback. */
function ModelNote({
  answeredBy,
}: {
  answeredBy: AnsweredBy | null | undefined;
}) {
  if (!answeredBy) return null;
  const { location, model, reason } = answeredBy;
  if (location === 'local')
    return (
      <span className="jt-ask-model">Answered by {model}, running locally</span>
    );
  const why =
    reason === 'skill'
      ? ' for this multi-step task'
      : reason === 'fallback'
        ? ': the local model was unavailable'
        : '';
  return (
    <span className="jt-ask-model jt-ask-model--cloud">
      Answered by {model} in the cloud{why}
    </span>
  );
}

export function UserBubble({ text }: { text: string }) {
  return <div className="jt-ask-user">{text}</div>;
}

/** The final text arrives whole; new answers fade in word by word (ch-word).
 * **bold** markers become real bold text (answerText.ts), never raw asterisks. */
function AnswerText({ text, animate }: { text: string; animate: boolean }) {
  const segments = boldSegments(text);
  if (!animate)
    return (
      <p className="jt-ask-answer">
        {segments.map((segment, i) =>
          segment.bold ? (
            <strong key={i}>{segment.text}</strong>
          ) : (
            <Fragment key={i}>{segment.text}</Fragment>
          ),
        )}
      </p>
    );
  let index = 0; // word position across segments, for the fade-in delay
  return (
    <p className="jt-ask-answer">
      <span className="jt-sr-only">{plainAnswer(text)}</span>
      <span aria-hidden="true">
        {segments.map((segment, si) => {
          const words = segment.text.split(' ');
          const spans = words.map((word, wi) => {
            const delay = Math.min(index++ * WORD_STEP_S, MAX_WORD_DELAY_S);
            return (
              <span
                key={wi}
                className="jt-ask-word"
                style={{ animationDelay: `${delay.toFixed(3)}s` }}
              >
                {word}
                {wi < words.length - 1 ? ' ' : ''}
              </span>
            );
          });
          return segment.bold ? (
            <strong key={si}>{spans}</strong>
          ) : (
            <Fragment key={si}>{spans}</Fragment>
          );
        })}
      </span>
    </p>
  );
}

interface AssistantMessageProps {
  entry: Entry;
  animate: boolean;
  busy: boolean;
  onDecide: (
    recommendation: Recommendation,
    status: Decision['status'],
  ) => void;
  onAskMore: (question: string) => void;
  onRegenerate: (question: string) => void;
  onShowEvidence: () => void;
}

export function AssistantMessage({
  entry,
  animate,
  busy,
  onDecide,
  onAskMore,
  onRegenerate,
  onShowEvidence,
}: AssistantMessageProps) {
  const [copied, setCopied] = useState(false);
  const { response } = entry;
  const tools = Array.from(new Set(response.evidence.map((e) => e.tool)));
  async function copy() {
    try {
      await navigator.clipboard.writeText(plainAnswer(response.answer));
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }
  return (
    <div className="jt-ask-turn">
      <JTile variant="avatar" />
      <div className="jt-ask-turn__body">
        <StepsSummary steps={entry.steps} elapsedMs={entry.elapsedMs} />
        <AnswerText text={response.answer} animate={animate} />
        {response.recommendation && (
          <RecommendationCard
            recommendation={response.recommendation}
            onDecide={onDecide}
            onAskMore={onAskMore}
          />
        )}
        <div className="jt-ask-actions">
          <button
            type="button"
            className="jt-ask-action"
            aria-label={copied ? 'Answer copied' : 'Copy answer'}
            title={copied ? 'Copied' : 'Copy'}
            onClick={() => void copy()}
          >
            <Icon name={copied ? 'check' : 'copy'} size={16} />
          </button>
          <button
            type="button"
            className="jt-ask-action"
            aria-label="Ask again"
            title="Ask again"
            disabled={busy}
            onClick={() => onRegenerate(entry.question)}
          >
            <Icon name="regenerate" size={16} />
          </button>
          {response.evidence.length ? (
            <button
              type="button"
              className="jt-ask-sources"
              onClick={onShowEvidence}
            >
              Sources: {response.evidence.length} evidence{' '}
              {response.evidence.length === 1 ? 'item' : 'items'}
            </button>
          ) : (
            <span className="jt-ask-sources jt-ask-sources--none">
              No evidence sources were returned with this answer.
            </span>
          )}
          <ModelNote answeredBy={response.answered_by} />
        </div>
        {tools.length > 0 && (
          <div className="jt-ask-chips">
            {tools.map((tool) => (
              <button
                key={tool}
                type="button"
                className="jt-ask-chip"
                onClick={onShowEvidence}
              >
                {tool}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function PendingMessage({ pending }: { pending: Pending }) {
  return (
    <>
      <UserBubble text={pending.question} />
      <div className="jt-ask-turn">
        <JTile variant="avatar" />
        <div className="jt-ask-turn__body">
          <LiveProgress steps={pending.steps} demo={isAgentDemo} />
        </div>
      </div>
    </>
  );
}
