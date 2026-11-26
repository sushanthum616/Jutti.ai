import { describe, expect, it } from 'vitest';
import { dashboardToday } from '../src/features/dashboard/api';
import { periodRange } from '../src/features/dashboard/model';

describe('dashboardToday (demo mode)', () => {
  it('anchors the date picker to the last day of the sample snapshots', () => {
    const today = dashboardToday(new Date(2026, 10, 25));
    expect([today.getFullYear(), today.getMonth(), today.getDate()]).toEqual([
      2026, 8, 22,
    ]);
  });

  it('makes the picker ranges match the sample period labels', () => {
    const today = dashboardToday(new Date(2026, 10, 25));
    // "Sep 16 – 22, 2026" and "Aug 24 – Sep 22, 2026" in fixtures.json
    expect(periodRange('7d', today)).toMatchObject({
      start: '2026-09-16',
      end: '2026-09-22',
    });
    expect(periodRange('30d', today)).toMatchObject({
      start: '2026-08-24',
      end: '2026-09-22',
    });
  });
});
