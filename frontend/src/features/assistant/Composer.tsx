import {
  useEffect,
  useLayoutEffect,
  useRef,
  type FormEvent,
  type KeyboardEvent,
  type RefObject,
} from 'react';
import { Icon } from './icons';
import { isAgentDemo } from '../../services/apiClient';
import { ACCEPTED_FILES, type UploadedFile } from './attachment/fileApi';
import './composer.css';

const ATTACH_DEMO = 'Reading spreadsheets needs the live agent';
const ATTACH_HINT =
  'Attach a CSV or Excel file: I’ll calculate totals, averages and top rows from it';
const RECEIPT_DEMO = 'Reading invoices needs the live agent';
const AUTO_ONLY = 'The agent picks the right checks automatically for now';
/** The box starts one line tall and grows with the text up to this, then scrolls. */
const MAX_INPUT_HEIGHT_PX = 200;
const PHONE_QUERY = '(max-width: 600px)';

/** Fit the box to its text (desktop). Phones keep their fixed one-line box. */
function useAutoGrow(
  ref: RefObject<HTMLTextAreaElement | null>,
  value: string,
) {
  useLayoutEffect(() => {
    const box = ref.current;
    if (!box) return;
    if (window.matchMedia?.(PHONE_QUERY)?.matches) {
      box.style.height = '';
      return;
    }
    box.style.height = 'auto';
    const fit = Math.min(box.scrollHeight, MAX_INPUT_HEIGHT_PX);
    box.style.height = `${fit}px`;
    box.style.overflowY =
      box.scrollHeight > MAX_INPUT_HEIGHT_PX ? 'auto' : 'hidden';
  }, [ref, value]);
}

/**
 * Put the cursor in the message box when it is free and nothing else has focus.
 * Needed because the start screen and the thread each render their own composer:
 * after the first question a new textarea appears and focus fell back to <body>,
 * so a typed follow-up went nowhere. Never steals focus from something the user
 * chose (an evidence link, a dialog), and skips touch screens, where focusing
 * would open the on-screen keyboard.
 */
function useFocusWhenFree(busy: boolean) {
  const inputRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (busy) return;
    const active = document.activeElement;
    if (active && active !== document.body) return;
    if (!window.matchMedia?.('(pointer: fine)')?.matches) return;
    inputRef.current?.focus({ preventScroll: true });
  }, [busy]);
  return inputRef;
}

/**
 * Chat.dc.html "Who answers" switch. The agent has one entry point today, so only
 * Auto is selectable; the specialist options are shown but marked unavailable.
 */
export function AgentSwitch() {
  return (
    <div role="group" aria-label="Who answers" className="jt-ask-switch">
      <span className="jt-ask-switch__ind" aria-hidden="true" />
      <button type="button" aria-pressed="true" className="jt-ask-switch__opt">
        Auto
      </button>
      {['Inventory', 'Analyst'].map((label) => (
        <button
          key={label}
          type="button"
          aria-pressed="false"
          aria-disabled="true"
          title={AUTO_ONLY}
          className="jt-ask-switch__opt"
        >
          {label}
        </button>
      ))}
    </div>
  );
}

interface ComposerProps {
  variant: 'start' | 'thread';
  value: string;
  busy: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onCancel: () => void;
  /** A supplier invoice photo was chosen (live agent only). */
  onReceipt?: (file: File) => void;
  receiptBusy?: boolean;
  /** A CSV/Excel file was chosen (live agent only). */
  onAttach?: (file: File) => void;
  attachment?: UploadedFile | null;
  attaching?: boolean;
  onRemoveAttachment?: () => void;
}

/** The chat's attached spreadsheet, above the message box. */
function AttachmentChip({
  attachment,
  attaching,
  busy,
  onRemove,
}: {
  attachment: UploadedFile | null;
  attaching: boolean;
  busy: boolean;
  onRemove?: () => void;
}) {
  if (attaching)
    return (
      <div className="jt-ask-filechip" role="status">
        <Icon name="doc" size={14} strokeWidth={1.8} />
        Reading the file…
      </div>
    );
  if (!attachment) return null;
  return (
    <div className="jt-ask-filechip">
      <Icon name="doc" size={14} strokeWidth={1.8} />
      <span className="jt-ask-filechip__name">{attachment.name}</span>
      <span className="jt-ask-filechip__meta">
        {attachment.rows.toLocaleString()} rows · {attachment.columns.length}{' '}
        columns
      </span>
      <button
        type="button"
        className="jt-ask-filechip__remove"
        aria-label={`Remove ${attachment.name}`}
        disabled={busy}
        onClick={onRemove}
      >
        <Icon name="close" size={12} strokeWidth={2.2} />
      </button>
    </div>
  );
}

export function Composer({
  variant,
  value,
  busy,
  onChange,
  onSubmit,
  onCancel,
  onReceipt,
  receiptBusy = false,
  onAttach,
  attachment = null,
  attaching = false,
  onRemoveAttachment,
}: ComposerProps) {
  const start = variant === 'start';
  const fileRef = useRef<HTMLInputElement>(null);
  const sheetRef = useRef<HTMLInputElement>(null);
  const canAttach = Boolean(onAttach) && !isAgentDemo && !attaching && !busy;
  const canReceipt = Boolean(onReceipt) && !isAgentDemo && !receiptBusy;
  const inputRef = useFocusWhenFree(busy);
  useAutoGrow(inputRef, value);
  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    onSubmit();
  }
  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      onSubmit();
    }
  }
  return (
    <form
      className={`jt-ask-composer jt-ask-composer--${variant}`}
      onSubmit={handleSubmit}
    >
      <AttachmentChip
        attachment={attachment}
        attaching={attaching}
        busy={busy}
        onRemove={onRemoveAttachment}
      />
      <label htmlFor="jt-ask-message" className="jt-sr-only">
        Message JUTTI.AI
      </label>
      <textarea
        ref={inputRef}
        id="jt-ask-message"
        className="jt-ask-composer__input"
        rows={1}
        maxLength={2000}
        placeholder={
          attachment
            ? `Ask about ${attachment.name}…`
            : start
              ? 'Ask about sales, stock, food cost, waste…'
              : 'Ask a follow-up about sales or stock…'
        }
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={handleKeyDown}
      />
      <div className="jt-ask-composer__row">
        <button
          type="button"
          className="jt-ask-round jt-ask-composer__extra"
          aria-label="Attach a CSV or Excel file"
          aria-disabled={!canAttach}
          title={isAgentDemo ? ATTACH_DEMO : ATTACH_HINT}
          onClick={() => canAttach && sheetRef.current?.click()}
        >
          <Icon name="attach" size={17} strokeWidth={1.7} />
        </button>
        <input
          ref={sheetRef}
          type="file"
          accept={ACCEPTED_FILES}
          style={{ display: 'none' }}
          data-testid="sheet-file"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = '';
            if (file && onAttach) onAttach(file);
          }}
        />
        <button
          type="button"
          className="jt-ask-round jt-ask-composer__extra"
          aria-label="Add a supplier invoice photo"
          aria-disabled={!canReceipt}
          title={
            isAgentDemo
              ? RECEIPT_DEMO
              : receiptBusy
                ? 'Reading an invoice…'
                : 'Photo of a supplier invoice: I’ll propose what to add to stock'
          }
          onClick={() => canReceipt && fileRef.current?.click()}
        >
          <Icon name="camera" size={17} strokeWidth={1.7} />
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          capture="environment"
          style={{ display: 'none' }}
          data-testid="invoice-file"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = '';
            if (file && onReceipt) onReceipt(file);
          }}
        />
        {!start && <AgentSwitch />}
        <span
          className={`jt-ask-scope ${start ? 'jt-ask-scope--pill' : 'jt-ask-scope--plain'}`}
          title="The agent answers for one restaurant, set on its server"
        >
          <Icon name="pin" size={14} strokeWidth={1.9} />
          {isAgentDemo ? 'Sample restaurant' : 'Your restaurant'}
        </span>
        {busy && !isAgentDemo ? (
          <button
            type="button"
            className="jt-ask-send"
            aria-label="Cancel request"
            onClick={onCancel}
          >
            <Icon name="stop" size={16} strokeWidth={2.3} />
          </button>
        ) : (
          <button
            type="submit"
            className="jt-ask-send"
            aria-label="Send question"
            disabled={busy || !value.trim()}
          >
            <Icon name="send" size={18} strokeWidth={2.3} />
          </button>
        )}
      </div>
    </form>
  );
}
