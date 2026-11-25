import { useState } from 'react';
import { ThinkingDots } from '../../jutti';
import { Icon, toolFamily } from './icons';
import type { AgentStep } from './stream';

const STATUS_TEXT: Record<AgentStep['status'], string> = {
  running: 'Running',
  done: 'Done',
  unavailable: 'Data unavailable',
  invalid_request: 'Could not run this check',
};

function StepMark({ status }: { status: AgentStep['status'] }) {
  if (status === 'done')
    return (
      <span className="jt-ask-step__mark jt-ask-step__mark--done">
        <Icon name="check" size={12} stroke="#F3C969" strokeWidth={3.4} />
      </span>
    );
  if (status === 'running')
    return (
      <span className="jt-ask-step__mark jt-ask-step__mark--running">
        <span className="jt-ask-step__spin" />
      </span>
    );
  return <span className="jt-ask-step__mark jt-ask-step__mark--failed">!</span>;
}

/** Chat.dc.html live timeline: one row per agent step, line on the left. */
export function StepTimeline({ steps }: { steps: readonly AgentStep[] }) {
  return (
    <ol className="jt-ask-steps" aria-label="Agent steps">
      <span className="jt-ask-steps__rail" aria-hidden="true" />
      {steps.map((step) => {
        const family = toolFamily(step.tool);
        return (
          <li key={step.id} className="jt-ask-step">
            <StepMark status={step.status} />
            <span className="jt-ask-step__body">
              <span className="jt-ask-step__agent">
                <span className={`jt-ask-dot jt-ask-dot--${family.tone}`} />
                {family.name}
              </span>
              <span className="jt-ask-step__title">{step.label}</span>
              <span className="jt-ask-step__tool">
                {step.tool}()
                <span className="jt-sr-only">
                  {' '}
                  · {STATUS_TEXT[step.status]}
                </span>
                {(step.status === 'unavailable' ||
                  step.status === 'invalid_request') && (
                  <span aria-hidden="true"> · {STATUS_TEXT[step.status]}</span>
                )}
              </span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** While the agent works: live steps, then the T1 relay dots. */
export function LiveProgress({
  steps,
  demo,
}: {
  steps: readonly AgentStep[];
  demo: boolean;
}) {
  const running = steps.some((step) => step.status === 'running');
  const label = demo
    ? 'Loading a sample response…'
    : running
      ? 'Agents at work…'
      : steps.length
        ? 'Thinking about the results…'
        : 'Thinking…';
  return (
    <>
      {steps.length > 0 && <StepTimeline steps={steps} />}
      <ThinkingDots label={label} className="jt-ask-relay" />
    </>
  );
}

/** After the answer: "N steps · 6.2 s" pill that expands the timeline. */
export function StepsSummary({
  steps,
  elapsedMs,
}: {
  steps: readonly AgentStep[];
  elapsedMs: number;
}) {
  const [open, setOpen] = useState(false);
  if (!steps.length) return null;
  const families = Array.from(
    new Map(
      steps.map((s) => [toolFamily(s.tool).tone, toolFamily(s.tool)]),
    ).values(),
  );
  return (
    <>
      <button
        type="button"
        className="jt-ask-summary"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <span className="jt-ask-summary__dots">
          {families.map((family) => (
            <span
              key={family.tone}
              className={`jt-ask-summary__dot jt-ask-tone--${family.tone === 'gold' ? 'ink' : family.tone}`}
            >
              <Icon
                name={family.icon}
                size={11}
                stroke={family.tone === 'gold' ? '#F3C969' : '#FFFFFF'}
                strokeWidth={2.6}
              />
            </span>
          ))}
        </span>
        <span className="jt-ask-summary__text">
          <strong>
            1 agent · {steps.length} {steps.length === 1 ? 'step' : 'steps'}
          </strong>{' '}
          · {(elapsedMs / 1000).toFixed(1)} s
        </span>
        <Icon name="chevronDown" size={14} strokeWidth={2} />
      </button>
      {open && <StepTimeline steps={steps} />}
    </>
  );
}
