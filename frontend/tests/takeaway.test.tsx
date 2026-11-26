import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import ForecastPage from '../src/features/forecast/ForecastPage';
import { getForecast } from '../src/features/forecast/api';

// Invented boundary-test values; never a fallback for the real local export.
const metric = { rows: 1, mae_units: 2, wape_percent: 20 };
const snapshot = {
  dataset_kind: 'supplied_takeaway_orders',
  model_version: 'takeaway-observed-rf-v1',
  production_ready: false,
  forecast_status: 'historical_evaluation_only',
  source_manifest_sha256: 'a'.repeat(64),
  source_rows: 12,
  source_items: 2,
  source_restaurants: 1,
  source_start: '2018-01-01',
  source_end: '2019-08-03',
  training_range: ['2017-01-01', '2018-12-31'],
  test_range: ['2019-04-01', '2019-07-31'],
  training_rows: 30,
  test: {
    rows: 1,
    baseline: metric,
    model: metric,
    by_item: [
      {
        restaurant_key: 'example',
        menu_item_key: 'a',
        rows: 1,
        baseline: metric,
        model: metric,
      },
    ],
  },
  coverage: [
    {
      restaurant_key: 'example',
      menu_item_key: 'a',
      calendar_days: 122,
      scored_days: 1,
      unknown_label_days: 1,
      observed_label_insufficient_history_days: 120,
    },
  ],
  items: [
    {
      restaurant_key: 'example',
      menu_item_key: 'a',
      name: 'Example item',
      validation_days: 1,
    },
    {
      restaurant_key: 'example',
      menu_item_key: 'b',
      name: 'Unvalidated item',
      validation_days: 0,
    },
  ],
  series: [
    {
      restaurant_key: 'example',
      menu_item_key: 'a',
      date: '2019-04-01',
      quantity_observed: 10,
      baseline_prediction: 12,
      model_prediction: 8,
    },
  ],
  limitations: ['Unknown completeness'],
};

describe('Takeaway model replaces synthetic forecasts', () => {
  it('loads measured historical results and exposes unvalidated-item limits', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify(snapshot)));
    vi.stubGlobal('fetch', fetchMock);
    render(
      <MemoryRouter>
        <ForecastPage />
      </MemoryRouter>,
    );
    await screen.findByText('No live forecast yet.', { exact: false });
    expect(fetchMock.mock.calls[0][0]).toBe('/takeaway/summary.json');
    expect(screen.getByText('Not production ready')).toBeInTheDocument();
    expect(screen.queryByText('The week ahead')).not.toBeInTheDocument();
    expect(
      screen.queryByText(/no eligible validation days/),
    ).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Menu item/ }));
    await user.click(
      within(
        screen.getByRole('listbox', { name: 'Forecast menu item' }),
      ).getByRole('option', { name: /Unvalidated item/ }),
    );
    expect(screen.getByText(/no eligible validation days/)).toBeInTheDocument();
    expect(screen.getAllByText('Not scored').length).toBeGreaterThan(0);
  });

  it('does not replace missing data with invented predictions', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('', { status: 404 })),
    );
    render(
      <MemoryRouter>
        <ForecastPage />
      </MemoryRouter>,
    );
    await screen.findByRole('alert');
    expect(
      screen.getByText(/results are not available locally/),
    ).toBeInTheDocument();
    expect(screen.queryByText('Active model')).not.toBeInTheDocument();
    expect(screen.queryByText('218')).not.toBeInTheDocument();
  });

  it('shows the v3 next-7-days forecast with its research limits', async () => {
    const day = (date: string, weekday: string, horizon: number) => ({
      restaurant_key: 'example',
      menu_item_key: 'a',
      date,
      weekday,
      horizon,
      baseline_prediction: 10,
      model_prediction: 9.5,
    });
    const v3 = {
      ...snapshot,
      model_version: 'takeaway-horizon-rf-v3',
      forecast_status: 'research_forecast',
      series_horizon_days: 1,
      forward: {
        origin_date: '2026-12-05',
        source_origin_date: '2019-08-03',
        dates_shifted: true,
        rows: [
          day('2026-12-06', 'Sunday', 1),
          day('2026-12-12', 'Saturday', 7),
        ],
      },
    };
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(v3))),
    );
    render(
      <MemoryRouter>
        <ForecastPage />
      </MemoryRouter>,
    );
    await screen.findByText(/Next 7 days, Dec 6/);
    expect(
      screen.queryByText('No live forecast yet.', { exact: false }),
    ).not.toBeInTheDocument();
    const table = screen.getByRole('table', {
      name: 'Next 7 days forecast for Example item',
    });
    expect(within(table).getByText('Sat, Dec 12')).toBeInTheDocument();
    expect(within(table).getByText('19.00')).toBeInTheDocument(); // 7-day total
    expect(screen.getByText(/can’t be\s+checked/)).toBeInTheDocument();
    expect(screen.getByText('Not production ready')).toBeInTheDocument();
  });

  it('rejects a v3 payload that claims production readiness', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            ...snapshot,
            model_version: 'takeaway-horizon-rf-v3',
            production_ready: true,
          }),
        ),
      ),
    );
    await expect(getForecast()).rejects.toThrow('invalid or incompatible');
  });

  it('rejects production claims and incompatible payloads', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response(JSON.stringify({ ...snapshot, production_ready: true })),
        ),
    );
    await expect(getForecast()).rejects.toThrow('invalid or incompatible');
  });
});
