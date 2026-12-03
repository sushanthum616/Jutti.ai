import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import {
  LiveProgress,
  StepsSummary,
} from '../src/features/assistant/AgentProgress';
import { roleForTool } from '../src/features/assistant/specialists';
import {
  applyStepEvent,
  type AgentStep,
} from '../src/features/assistant/stream';

const step = (
  id: string,
  tool: string,
  role: AgentStep['role'],
  status: AgentStep['status'] = 'done',
): AgentStep => ({ id, tool, label: `Running ${tool}`, role, status });

describe('specialist roles on agent steps', () => {
  it('uses the role the agent sent, not a guess from the tool name', () => {
    const steps = applyStepEvent([], {
      type: 'step_started',
      run_id: 'r',
      step_id: 's1',
      tool: 'web_search',
      label: 'Searching the web',
      role: 'inventory',
    });
    expect(steps[0].role).toBe('inventory');
  });

  it('falls back to the tool name when an older agent sends no role', () => {
    expect(roleForTool('get_stock_levels')).toBe('inventory');
    expect(roleForTool('check_forecast_shortages')).toBe('inventory');
    expect(roleForTool('compare_sales')).toBe('analyst');
    expect(roleForTool('get_demand_forecast')).toBe('analyst');
    expect(roleForTool('search_restaurant_docs')).toBe('orchestrator');
  });

  it('shows the Orchestrator handing off when the work moves to a specialist', () => {
    render(
      <LiveProgress
        demo={false}
        steps={[
          step('1', 'compare_sales', 'analyst'),
          step('2', 'get_top_dishes', 'analyst'),
          step('3', 'get_stock_levels', 'inventory', 'running'),
        ]}
      />,
    );
    const rows = within(
      screen.getByRole('list', { name: 'Agent steps' }),
    ).getAllByRole('listitem');
    expect(rows[0]).toHaveTextContent(
      /Orchestrator\s*→\s*hands off to Analyst/,
    );
    // Same specialist again: no second handoff.
    expect(rows[1]).not.toHaveTextContent('Orchestrator');
    expect(rows[2]).toHaveTextContent(
      /Orchestrator\s*→\s*hands off to Inventory/,
    );
    expect(
      screen.getByRole('status', { name: 'Inventory at work…' }),
    ).toBeInTheDocument();
  });

  it('says the Orchestrator is reading before any step starts', () => {
    render(<LiveProgress demo={false} steps={[]} />);
    expect(
      screen.getByRole('status', {
        name: 'Orchestrator is reading your question…',
      }),
    ).toBeInTheDocument();
  });

  it('names the specialists that worked in the finished summary', async () => {
    render(
      <StepsSummary
        elapsedMs={6200}
        steps={[
          step('1', 'compare_sales', 'analyst'),
          step('2', 'check_forecast_shortages', 'inventory'),
        ]}
      />,
    );
    const summary = screen.getByRole('button', {
      name: /Analyst \+ Inventory · 2 steps · 6\.2 s/,
    });
    await userEvent.setup().click(summary);
    expect(screen.getByRole('list', { name: 'Agent steps' })).toBeVisible();
  });
});
