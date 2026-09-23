import { useSearchParams } from 'react-router-dom';
import type { Period } from '../types/contracts';
export function usePeriod() {
  const [params, setParams] = useSearchParams();
  const period: Period = params.get('period') === '30d' ? '30d' : '7d';
  return [
    period,
    (value: Period) =>
      setParams((previous) => {
        previous.set('period', value);
        return previous;
      }),
  ] as const;
}
