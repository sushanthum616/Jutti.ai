import { Fragment, useEffect, useRef, type ReactNode } from 'react';
import { Icon } from './icons';
import { AssistantMessage, PendingMessage, UserBubble } from './Message';
import { EvidencePanel } from './EvidencePanel';
import { InvoiceCard } from './invoice/InvoiceCard';
import type { ApprovedLine } from './invoice/invoiceApi';
import type { InvoiceItem } from './invoice/useInvoices';
import { isAgentDemo } from '../../services/apiClient';
import type { Decision, Recommendation } from '../../types/contracts';
import type { AssistantChat, Entry } from './useAssistantChat';

interface ThreadProps {
  chat: AssistantChat;
  composer: ReactNode;
  errorBox: ReactNode;
  evidenceEntry: Entry | null;
  evidenceHidden: boolean;
  onToggleEvidence: () => void;
  onShowEvidence: (entry: Entry) => void;
  onNewChat: () => void;
  onDecide: (
    recommendation: Recommendation,
    status: Decision['status'],
  ) => void;
  invoices: InvoiceItem[];
  onApproveInvoice: (id: string, lines: ApprovedLine[]) => void;
  onDismissInvoice: (id: string) => void;
}

function prefersReducedMotion() {
  return (
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? true
  );
}

/** Chat.dc.html: thread header, conversation, composer, Evidence panel. */
export function Thread({
  chat,
  composer,
  errorBox,
  evidenceEntry,
  evidenceHidden,
  onToggleEvidence,
  onShowEvidence,
  onNewChat,
  onDecide,
  invoices,
  onApproveInvoice,
  onDismissInvoice,
}: ThreadProps) {
  const endRef = useRef<HTMLDivElement>(null);
  const { entries, pending } = chat;
  const title =
    entries[0]?.question ??
    pending?.question ??
    (invoices.length ? 'Supplier invoice' : 'New chat');
  // Invoices sit after the answers that existed when the photo was taken.
  const invoicesAfter = (count: number) =>
    invoices
      .filter((item) => item.afterEntries === count)
      .map((item) => (
        <InvoiceCard
          key={item.id}
          item={item}
          onApprove={(lines) => onApproveInvoice(item.id, lines)}
          onDismiss={() => onDismissInvoice(item.id)}
        />
      ));

  // Follow the newest message. The marker sits after the composer and footnote, so
  // scrolling to it shows the latest text above the pinned box, not hidden under it.
  useEffect(() => {
    endRef.current?.scrollIntoView?.({
      behavior: prefersReducedMotion() ? 'auto' : 'smooth',
      block: 'end',
    });
  }, [entries, pending, invoices]);

  return (
    <>
      <header className="jt-ask-head">
        <h1 className="jt-ask-head__title">{title}</h1>
        <span className="jt-ask-head__chip">
          <Icon name="pinDot" size={13} strokeWidth={1.8} />
          {isAgentDemo ? 'Scripted demo' : 'Read-only · your restaurant'}
        </span>
        {evidenceEntry && (
          <button
            type="button"
            className="jt-ask-round"
            aria-label={evidenceHidden ? 'Show evidence' : 'Hide evidence'}
            aria-expanded={!evidenceHidden}
            onClick={onToggleEvidence}
          >
            <Icon name="doc" size={16} strokeWidth={1.9} />
          </button>
        )}
        <button
          type="button"
          className="jt-ask-btn jt-ask-btn--gloss jt-ask-head__new"
          disabled={chat.busy}
          onClick={onNewChat}
        >
          + New chat
        </button>
      </header>

      <div className="jt-ask-thread">
        <section aria-label="Conversation" className="jt-ask-conv">
          <div className="jt-ask-conv__list">
            {invoicesAfter(0)}
            {entries.map((entry, index) => (
              <Fragment key={entry.response.run_id}>
                <div className="jt-ask-conv__pair">
                  <UserBubble text={entry.question} />
                  <AssistantMessage
                    entry={entry}
                    animate={entry.response.run_id === chat.arrivedRunId}
                    busy={chat.busy}
                    onDecide={onDecide}
                    onAskMore={chat.setInput}
                    onRegenerate={(question) => void chat.submit(question)}
                    onShowEvidence={() => onShowEvidence(entry)}
                  />
                </div>
                {invoicesAfter(index + 1)}
              </Fragment>
            ))}
            {pending && <PendingMessage pending={pending} />}
            {errorBox}
          </div>
          {composer}
          <span className="jt-ask-conv__foot">
            {isAgentDemo
              ? 'Demo responses are scripted. Decisions last only on this page.'
              : 'JUTTI.AI explains your restaurant data. Every number links to its source.'}
          </span>
          <div ref={endRef} className="jt-ask-conv__end" />
        </section>

        {evidenceEntry && !evidenceHidden && (
          <EvidencePanel entry={evidenceEntry} onClose={onToggleEvidence} />
        )}
      </div>
    </>
  );
}
