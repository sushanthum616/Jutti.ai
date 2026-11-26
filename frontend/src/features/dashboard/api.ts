import { dashboardSchema, type Period } from '../../types/contracts';
import { isDemo, demo, request } from '../../services/apiClient';
import fixtures from '../../services/fixtures.json';
export const getDashboard = (period: Period, signal?: AbortSignal) =>
  isDemo
    ? demo(dashboardSchema, fixtures.dashboards[period], signal)
    : request(`/dashboard/summary?period=${period}`, dashboardSchema, {
        signal,
      });

/** A local Date for a "YYYY-MM-DD" day (no UTC shift). */
function localDay(iso: string): Date {
  const [year, month, day] = iso.split('-').map(Number);
  return new Date(year, month - 1, day);
}

/**
 * "Today" for the dashboard date picker. The demo snapshots are fixed (they end on
 * 2026-09-22), so in demo mode the picker counts from their last day and its ranges
 * match the sample labels. With a real backend it is the actual date.
 */
export function dashboardToday(now = new Date()): Date {
  if (!isDemo) return now;
  const trend = fixtures.dashboards['7d'].trend;
  return localDay(trend[trend.length - 1].date);
}
