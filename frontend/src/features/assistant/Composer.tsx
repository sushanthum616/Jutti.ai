import { useEffect, useRef, type FormEvent, type KeyboardEvent } from 'react';
import { Icon } from './icons';
import { isAgentDemo } from '../../services/apiClient';
import './composer.css';

const NOT_YET = 'Attachments are not supported yet';
const AUTO_ONLY = 'The agent picks the right checks automatically for now';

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
}

export function Composer({
  variant,
  value,
  busy,
  onChange,
  onSubmit,
  onCancel,
}: ComposerProps) {
  const start = variant === 'start';
  const inputRef = useFocusWhenFree(busy);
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
      <label htmlFor="jt-ask-message" className="jt-sr-only">
        Message JUTTI.AI
      </label>
      <textarea
        ref={inputRef}
        id="jt-ask-message"
        className="jt-ask-composer__input"
        rows={start ? 3 : 2}
        maxLength={2000}
        placeholder={
          start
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
          aria-label="Attach file or image"
          aria-disabled="true"
          title={NOT_YET}
        >
          <Icon name="attach" size={17} strokeWidth={1.7} />
        </button>
        <button
          type="button"
          className="jt-ask-round jt-ask-composer__extra"
          aria-label="Take photo of a receipt"
          aria-disabled="true"
          title={NOT_YET}
        >
          <Icon name="camera" size={17} strokeWidth={1.7} />
        </button>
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
