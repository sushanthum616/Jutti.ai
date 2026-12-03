import { useState } from 'react';
import { ThinkingDots } from '../../jutti';
import { Icon } from './icons';
import { SPECIALISTS, type Role } from './specialists';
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

/** A specialist's chip: its colour and icon; it pulses while that step runs. */
function RoleChip({ role, working }: { role: Role; working: boolean }) {
  const specialist = SPECIALISTS[role];
  return (
    <span
      className={`jt-ask-role jt-ask-role--${specialist.tone}${working ? ' is-working' : ''}`}
    >
      <Icon
        name={specialist.icon}
        size={11}
        stroke={specialist.tone === 'gold' ? '#F3C969' : '#FFFFFF'}
        strokeWidth={2.6}
      />
      {specialist.name}
    </span>
  );
}

/**
 * Chat.dc.html live timeline: one row per agent step, line on the left. When
 * the work moves to another specialist, the row shows the handoff from the
 * Orchestrator ("Orchestrator → Inventory").
 */
export function StepTimeline({ steps }: { steps: readonly AgentStep[] }) {
  return (
    <ol className="jt-ask-steps" aria-label="Agent steps">
      <span className="jt-ask-steps__rail" aria-hidden="true" />
      {steps.map((step, index) => {
        const handoff =
          step.role !== 'orchestrator' &&
          (index === 0 || steps[index - 1].role !== step.role);
        return (
          <li key={step.id} className="jt-ask-step">
            <StepMark status={step.status} />
            <span className="jt-ask-step__body">
              <span className="jt-ask-step__agent">
                {handoff && (
                  <span className="jt-ask-handoff">
                    <span className="jt-ask-handoff__from">Orchestrator</span>
                    <span className="jt-ask-handoff__arrow" aria-hidden="true">
                      →
                    </span>
                    <span className="jt-sr-only"> hands off to </span>
                  </span>
                )}
                <RoleChip
                  role={step.role}
                  working={step.status === 'running'}
                />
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

/** The specialists these steps belong to, in the order they first worked. */
function rolesInOrder(steps: readonly AgentStep[]): Role[] {
  return Array.from(new Set(steps.map((step) => step.role)));
}

/** "Analyst + Inventory"; empty when there are no steps. */
function roleNames(steps: readonly AgentStep[]): string {
  return rolesInOrder(steps)
    .map((role) => SPECIALISTS[role].name)
    .join(' + ');
}

/** While the agent works: live steps, then the T1 relay dots. */
export function LiveProgress({
  steps,
  demo,
}: {
  steps: readonly AgentStep[];
  demo: boolean;
}) {
  const working = roleNames(steps.filter((step) => step.status === 'running'));
  const label = demo
    ? 'Loading a sample response…'
    : working
      ? `${working} at work…`
      : steps.length
        ? 'Orchestrator is writing the answer…'
        : 'Orchestrator is reading your question…';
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
  const families = rolesInOrder(steps).map((role) => SPECIALISTS[role]);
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
            {roleNames(steps)} · {steps.length}{' '}
            {steps.length === 1 ? 'step' : 'steps'}
          </strong>{' '}
          · {(elapsedMs / 1000).toFixed(1)} s
        </span>
        <Icon name="chevronDown" size={14} strokeWidth={2} />
      </button>
      {open && <StepTimeline steps={steps} />}
    </>
  );
}
