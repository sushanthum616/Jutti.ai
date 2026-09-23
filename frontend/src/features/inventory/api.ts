import { inventorySchema } from '../../types/contracts';
import { isDemo, demo, request } from '../../services/apiClient';
import fixtures from '../../services/fixtures.json';
export const getInventory = (signal?: AbortSignal) =>
  isDemo
    ? demo(inventorySchema.array(), fixtures.inventory, signal)
    : request('/inventory-items', inventorySchema.array(), { signal });
