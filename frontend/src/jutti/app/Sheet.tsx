import {
  useEffect,
  useId,
  useRef,
  type HTMLAttributes,
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
  useLayoutEffect,
} from 'react';
import { createPortal } from 'react-dom';
import '../styles';
import '../components/glass.css';
import './sheet.css';
import { cx } from '../components/cx';
import { Icon } from './Icon';
import { ICONS } from './nav';

export type SheetTone = 'dark' | 'light';

export interface SheetProps {
  open: boolean;
  onClose: () => void;
  /** Visible heading; also the dialog's accessible name. */
  title: ReactNode;
  /** Small line under the title (e.g. "Ingredient #12 · Produce"). */
  subtitle?: ReactNode;
  /** dark = Control Center smoked glass (default), light = frosted menu glass. */
  tone?: SheetTone;
  /** Desktop max width in px (design dialogs use 480–720). Phone is always full width. */
  width?: number;
  /** Sticky-free footer row (actions). On phone it stacks under the body. */
  footer?: ReactNode;
  /** Only render on phone widths (the "More" sheet). CSS-hidden on desktop. */
  phoneOnly?: boolean;
  className?: string;
  children?: ReactNode;
}

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * Control Center dialog: centered card on desktop, bottom sheet with a grabber on phone.
 * Esc and a scrim click close it; focus moves to the close button on open, Tab is kept
 * inside, and focus returns to the opener on close. Portals into its own `.jt-root`.
 */
export function Sheet({
  open,
  onClose,
  title,
  subtitle,
  tone = 'dark',
  width = 480,
  footer,
  phoneOnly = false,
  className,
  children,
}: SheetProps) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const onCloseRef = useRef(onClose);
  useLayoutEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!open) return;
    const opener =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    closeRef.current?.focus();
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onCloseRef.current();
      }
    };
    document.addEventListener('keydown', onKey);
    const { overflow } = document.body.style;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = overflow;
      if (opener && opener.isConnected) opener.focus();
    };
  }, [open]);

  if (!open || typeof document === 'undefined') return null;

  const trapTab = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'Tab' || !dialogRef.current) return;
    const items = Array.from(
      dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE),
    );
    if (items.length === 0) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  const onScrim = (e: MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget) onClose();
  };

  return createPortal(
    <div className="jt-root">
      <div
        className={cx(
          'jt-sheet-overlay',
          phoneOnly && 'jt-sheet-overlay--phone',
        )}
        onClick={onScrim}
        data-testid="jt-sheet-scrim"
      >
        <div
          ref={dialogRef}
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
          className={cx(
            'jt-sheet',
            tone === 'dark'
              ? 'jt-sheet--dark jt-cc mg-smoke'
              : 'jt-sheet--light mg',
            className,
          )}
          style={{ maxWidth: width }}
          onKeyDown={trapTab}
        >
          <span className="jt-sheet__grab" aria-hidden="true" />
          <div className="jt-sheet__head">
            <div className="jt-sheet__titles">
              <h2 id={titleId} className="jt-sheet__title">
                {title}
              </h2>
              {subtitle ? (
                <span className="jt-sheet__subtitle">{subtitle}</span>
              ) : null}
            </div>
            <button
              ref={closeRef}
              type="button"
              aria-label="Close"
              className="jt-sheet__close"
              onClick={onClose}
            >
              <Icon d={ICONS.close} size={15} strokeWidth={2.2} />
            </button>
          </div>
          {children}
          {footer ? <div className="jt-sheet__footer">{footer}</div> : null}
        </div>
      </div>
    </div>,
    document.body,
  );
}

/** The lighter tile inside a sheet (design `ccModule`; light tone uses the inner glass). */
export function SheetModule({
  className,
  ...rest
}: HTMLAttributes<HTMLDivElement>) {
  return <div className={cx('jt-sheet-module', className)} {...rest} />;
}
