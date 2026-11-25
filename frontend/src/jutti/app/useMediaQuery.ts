import { useSyncExternalStore } from 'react';

/** The phone breakpoint used by every design file: `@media (max-width: 600px)`. */
export const PHONE_QUERY = '(max-width: 600px)';

function media(query: string): MediaQueryList | null {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function')
    return null;
  return window.matchMedia(query);
}

/** True while the media query matches. False where matchMedia is missing (jsdom, SSR). */
export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (notify) => {
      const list = media(query);
      if (!list) return () => undefined;
      list.addEventListener('change', notify);
      return () => list.removeEventListener('change', notify);
    },
    () => media(query)?.matches ?? false,
    () => false,
  );
}

export const useIsPhone = () => useMediaQuery(PHONE_QUERY);
