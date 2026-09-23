import { orderSchema } from '../../types/contracts';
import { isDemo, demo, request } from '../../services/apiClient';
import fixtures from '../../services/fixtures.json';
export const getOrders = (signal?: AbortSignal) =>
  isDemo
    ? demo(orderSchema.array(), fixtures.orders, signal)
    : request('/orders', orderSchema.array(), { signal });
