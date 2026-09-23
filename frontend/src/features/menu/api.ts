import { menuSchema } from '../../types/contracts';
import { isDemo, demo, request } from '../../services/apiClient';
import fixtures from '../../services/fixtures.json';
export const getMenu = (signal?: AbortSignal) =>
  isDemo
    ? demo(menuSchema.array(), fixtures.menu, signal)
    : request('/menu-items', menuSchema.array(), { signal });
