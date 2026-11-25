import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import DashboardPage from '../src/features/dashboard/DashboardPage';
import {
  axisRange,
  periodRange,
  rangePeriod,
  sparkPath,
} from '../src/features/dashboard/model';

function Where() {
  const { pathname, search } = useLocation();
  return <output aria-label="location">{pathname + search}</output>;
}
function mount(entry = '/dashboard/demo') {
  render(
    <MemoryRouter initialEntries={[entry]}>
      <Routes>
        <Route path="/dashboard/demo" element={<DashboardPage />} />
        <Route path="/assistant" element={<Where />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('Demo dashboard (sample data)', () => {
  it('renders the 7-day sample KPIs, alerts, channels and chart', async () => {
    mount();
    expect(
      await screen.findByRole('article', { name: 'Total revenue' }),
    ).toHaveTextContent('$29,750');
    expect(
      screen.getByRole('article', { name: 'Food cost' }),
    ).toHaveTextContent('−2.1 pp');
    expect(
      screen.getByRole('link', { name: /3 ingredients need attention/ }),
    ).toHaveAttribute('href', '/inventory?status=attention');
    expect(screen.getByRole('cell', { name: 'Dine-in' })).toBeInTheDocument();
    expect(
      screen.getByRole('img', { name: /Sample daily net sales/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Weekly' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
  });
  it('Monthly switches the shared period to the 30-day sample', async () => {
    const user = userEvent.setup();
    mount();
    await screen.findByRole('article', { name: 'Total revenue' });
    await user.click(screen.getByRole('tab', { name: 'Monthly' }));
    expect(
      await screen.findByRole('article', { name: 'Total revenue' }),
    ).toHaveTextContent('$111,350');
    expect(
      screen.getByRole('button', { name: /vs previous period/ }),
    ).toBeInTheDocument();
  });
  it('switches the chart to orders and exports the sample report as CSV', async () => {
    const create = vi.fn(() => 'blob:x');
    vi.stubGlobal(
      'URL',
      Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() }),
    );
    const user = userEvent.setup();
    mount();
    await screen.findByRole('article', { name: 'Total revenue' });
    await user.click(screen.getByRole('radio', { name: 'Orders' }));
    expect(screen.getByRole('heading', { name: 'Orders' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Export report' }));
    expect(create).toHaveBeenCalledTimes(1);
  });
  it('hands questions to the Assistant instead of calling the agent', async () => {
    const user = userEvent.setup();
    mount();
    const panel = await screen.findByRole('complementary', {
      name: 'Ask JUTTI.AI',
    });
    await user.type(
      within(panel).getByLabelText('Message JUTTI.AI'),
      'Why is labor up?',
    );
    await user.click(within(panel).getByRole('button', { name: 'Send' }));
    expect(screen.getByRole('status', { name: 'location' })).toHaveTextContent(
      '/assistant?question=Why%20is%20labor%20up%3F',
    );
  });
});

describe('dashboard helpers', () => {
  it('maps the picker to the 7d / 30d sample periods', () => {
    const today = new Date(2026, 0, 20);
    expect(periodRange('7d', today)).toEqual({
      start: '2026-01-14',
      end: '2026-01-20',
      compare: 'prev',
    });
    expect(rangePeriod(periodRange('30d', today))).toBe('30d');
    expect(
      rangePeriod({ start: '2026-01-19', end: '2026-01-20', compare: 'none' }),
    ).toBe('7d');
  });
  it('draws sparklines on the 72x22 tile box and keeps the axis above every value', () => {
    expect(sparkPath([1])).toBeUndefined();
    expect(sparkPath([0, 10])).toBe('M2 18 L70 4');
    const { lo, hi } = axisRange([3400, 3940, 5240]);
    expect(lo).toBeLessThanOrEqual(3400);
    expect(hi).toBeGreaterThanOrEqual(5240);
  });
});
