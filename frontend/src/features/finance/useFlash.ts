import { useCallback, useEffect, useRef, useState } from 'react';

const TOAST_MS = 2600;

/** `flash(msg)` shows the page toast for 2.6s (design `flash`). */
export function useFlash() {
  const [toast, setToast] = useState('');
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );
  const flash = useCallback((message: string) => {
    if (timer.current) clearTimeout(timer.current);
    setToast(message);
    timer.current = setTimeout(() => setToast(''), TOAST_MS);
  }, []);
  return [toast, flash] as const;
}
