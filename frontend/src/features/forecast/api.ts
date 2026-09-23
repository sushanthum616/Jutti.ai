import { forecastSchema } from '../../types/contracts';
import { isDemo, demo, request } from '../../services/apiClient';
import fixtures from '../../services/fixtures.json';
export const getForecast = (signal?: AbortSignal) =>
  isDemo
    ? demo(forecastSchema, fixtures.forecast, signal)
    : request('/forecasts?days=7', forecastSchema, { signal });
