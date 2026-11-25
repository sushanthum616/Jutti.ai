import { useEffect, useState } from 'react';
import { matchesMedia, REDUCED_MOTION_QUERY } from '../useMediaQuery';

/**
 * Index that advances every `ms` through `count` items (hero phrases, report rows,
 * trust documents). Under reduced motion it never advances, as in the design.
 * `set` lets a click/hover pick an item; the cycle continues from there.
 */
export function useCycle(count: number, ms: number) {
  const [state, setState] = useState<{ index: number; prev: number | null }>({
    index: 0,
    prev: null,
  });
  useEffect(() => {
    if (matchesMedia(REDUCED_MOTION_QUERY)) return;
    const id = window.setInterval(() => {
      setState((s) => ({ index: (s.index + 1) % count, prev: s.index }));
    }, ms);
    return () => window.clearInterval(id);
  }, [count, ms]);
  return {
    index: state.index,
    prev: state.prev,
    set: (index: number) => setState((s) => ({ index, prev: s.index })),
  };
}
