import { useCallback, useSyncExternalStore } from 'react';

/** The design's phone breakpoint (`@media (max-width: 600px)` in every .dc.html). */
export const PHONE_QUERY = '(max-width: 600px)';
export const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)';

function getList(query: string): MediaQueryList | null {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function')
    return null;
  return window.matchMedia(query);
}

/** Live `matchMedia` result. False where matchMedia is unavailable (jsdom, SSR). */
export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const list = getList(query);
      if (!list) return () => {};
      list.addEventListener('change', onChange);
      return () => list.removeEventListener('change', onChange);
    },
    [query],
  );
  return useSyncExternalStore(
    subscribe,
    () => getList(query)?.matches ?? false,
    () => false,
  );
}

/** One-shot read, for effects that decide once on mount (e.g. the product video). */
export function matchesMedia(query: string): boolean {
  return getList(query)?.matches ?? false;
}
