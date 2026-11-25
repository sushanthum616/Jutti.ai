import {
  useEffect,
  useId,
  useRef,
  type ReactNode,
  useLayoutEffect,
} from 'react';
import { Icon } from './icons';

interface PhoneSheetProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Dark Control Center bottom sheet (MNewChat "All pages" sheet recipe).
 * Esc or the scrim closes it; focus moves to Close and returns to the opener.
 */
export function PhoneSheet({ title, onClose, children }: PhoneSheetProps) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement>(null);
  const onCloseRef = useRef(onClose);
  useLayoutEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') onCloseRef.current();
    }
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      opener?.focus?.();
    };
  }, []);

  return (
    <div
      className="jt-ask-scrim"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="jt-ask-sheet jt-cc"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <span className="jt-ask-sheet__grab" aria-hidden="true" />
        <div className="jt-ask-sheet__head">
          <h2 id={titleId} className="jt-ask-sheet__title">
            {title}
          </h2>
          <button
            ref={closeRef}
            type="button"
            className="jt-ask-sheet__close"
            aria-label="Close"
            onClick={onClose}
          >
            <Icon name="close" size={15} strokeWidth={2.2} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
