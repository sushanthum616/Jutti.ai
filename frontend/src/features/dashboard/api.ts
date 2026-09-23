import { dashboardSchema, type Period } from '../../types/contracts';
import { isDemo, demo, request } from '../../services/apiClient';
import fixtures from '../../services/fixtures.json';
export const getDashboard = (period: Period, signal?: AbortSignal) =>
  isDemo
    ? demo(dashboardSchema, fixtures.dashboards[period], signal)
    : request(`/dashboard/summary?period=${period}`, dashboardSchema, {
        signal,
      });
