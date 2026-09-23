import { financeSchema, type Period } from '../../types/contracts';
import { isDemo, demo, request } from '../../services/apiClient';
import fixtures from '../../services/fixtures.json';
export const getFinance = (period: Period, signal?: AbortSignal) =>
  isDemo
    ? demo(financeSchema, fixtures.finances[period], signal)
    : request(`/finance/summary?period=${period}`, financeSchema, { signal });
