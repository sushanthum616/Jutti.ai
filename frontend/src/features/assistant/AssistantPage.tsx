/**
 * Ask JUTTI.AI: the full-screen chat (NewChat/Chat.dc.html, MNewChat/MChat.dc.html).
 * Behaviour is the previous Assistant page's: read-only answers with evidence,
 * confirmed decisions, in-memory history; plus live agent steps from the stream.
 */
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { JuttiRoot } from '../../jutti';
import { PhoneTabBar } from '../../jutti/app';
import { ChatStart } from './ChatStart';
import { Composer } from './Composer';
import { DecisionDialog } from './DecisionDialog';
import { EvidenceList } from './EvidencePanel';
import { HistoryList, HistorySidebar } from './HistorySidebar';
import { useInvoices } from './invoice/useInvoices';
import { Icon, JTile } from './icons';
import { PhoneSheet } from './PhoneSheet';
import { Thread } from './Thread';
import { useAssistantChat, type Entry } from './useAssistantChat';
import { useDecision } from './useDecision';
import './assistant-chat.css';
import './thread.css';

type Sheet = 'history' | 'evidence' | null;

export default function AssistantPage() {
  const [params] = useSearchParams();
  const chat = useAssistantChat(params.get('question') ?? '');
  const decision = useDecision(chat.updateRecommendation);
  const invoices = useInvoices();
  const chatInvoices = invoices.forChat(chat.activeChat);
  // The newest answer is selected by default; a run the user picks stays selected
  // until the next answer arrives (derived, so no effect has to sync state).
  const [pick, setPick] = useState<{
    run: string | null;
    arrival: string | null;
  }>({
    run: null,
    arrival: null,
  });
  const selectedRun =
    pick.arrival === chat.arrivedRunId
      ? pick.run
      : (chat.arrivedRunId ?? pick.run);
  const setSelectedRun = (run: string | null) =>
    setPick({ run, arrival: chat.arrivedRunId });
  const [evidenceHidden, setEvidenceHidden] = useState(false);
  const [sheet, setSheet] = useState<Sheet>(null);
  const { entries, pending, busy } = chat;
  const inThread =
    entries.length > 0 || pending !== null || chatInvoices.length > 0;

  const withEvidence = entries.filter((e) => e.response.evidence.length);
  const evidenceEntry: Entry | null =
    entries.find(
      (e) => e.response.run_id === selectedRun && e.response.evidence.length,
    ) ??
    withEvidence[withEvidence.length - 1] ??
    null;

  function showEvidence(entry: Entry) {
    setSelectedRun(entry.response.run_id);
    setEvidenceHidden(false);
    if (window.matchMedia?.('(max-width: 600px)').matches) setSheet('evidence');
  }

  function changeChat(id?: number) {
    if (busy || decision.saving) return;
    chat.changeChat(id);
    setSelectedRun(null);
    setSheet(null);
    decision.close();
  }

  const disabled = busy || decision.saving;
  const composer = (
    <Composer
      variant={inThread ? 'thread' : 'start'}
      value={chat.input}
      busy={busy}
      onChange={chat.setInput}
      onSubmit={() => void chat.submit()}
      onCancel={chat.cancel}
      onReceipt={(file) =>
        void invoices.start(file, chat.activeChat, entries.length)
      }
      receiptBusy={invoices.reading}
      onAttach={(file) => void chat.attach(file)}
      attachment={chat.attachment}
      attaching={chat.attaching}
      onRemoveAttachment={chat.removeAttachment}
    />
  );
  const errorBox = chat.error ? (
    <div className="jt-ask-error" role="alert">
      {chat.error} Your question is preserved; try sending again.
    </div>
  ) : null;
  const historyProps = {
    chats: chat.visibleChats,
    activeChat: chat.activeChat,
    disabled,
    onNewChat: () => changeChat(),
    onSelect: (id: number) => changeChat(id),
  };

  return (
    <JuttiRoot canvas className="jt-assistant-root">
      <div className={`jt-ask-page ${inThread ? 'jt-ask-page--thread' : ''}`}>
        <HistorySidebar {...historyProps} />
        <main
          className={`jt-ask-main ${inThread ? 'jt-ask-main--thread' : 'jt-ask-main--start'}`}
        >
          {inThread ? (
            <header className="jt-ask-phead jt-ask-phead--thread">
              <button
                type="button"
                className="jt-ask-round"
                aria-label="Back to new chat"
                disabled={disabled}
                onClick={() => changeChat()}
              >
                <Icon name="chevronLeft" size={18} strokeWidth={2.2} />
              </button>
              <span className="jt-ask-phead__text">
                <span className="jt-ask-phead__title">
                  {entries[0]?.question ??
                    pending?.question ??
                    'Supplier invoice'}
                </span>
                <span className="jt-ask-phead__sub">
                  {busy ? 'JUTTI.AI is working…' : 'JUTTI.AI agent'}
                </span>
              </span>
              <button
                type="button"
                className="jt-ask-round"
                aria-label="Chat history"
                aria-haspopup="dialog"
                onClick={() => setSheet('history')}
              >
                <Icon name="history" size={18} strokeWidth={1.8} />
              </button>
              <button
                type="button"
                className="jt-ask-round"
                aria-label="Show evidence"
                disabled={!evidenceEntry}
                onClick={() => setSheet('evidence')}
              >
                <Icon name="doc" size={18} strokeWidth={1.8} />
              </button>
            </header>
          ) : (
            <header className="jt-ask-phead jt-ask-phead--start">
              <Link
                to="/dashboard/live"
                className="jt-ask-brand"
                aria-label="JUTTI.AI home"
              >
                <JTile variant="phone" />
                <span className="jt-ask-brand__word">JUTTI.AI</span>
              </Link>
              <button
                type="button"
                className="jt-ask-round"
                aria-label="Chat history"
                aria-haspopup="dialog"
                onClick={() => setSheet('history')}
              >
                <Icon name="history" size={18} strokeWidth={1.8} />
              </button>
            </header>
          )}

          {inThread ? (
            <Thread
              chat={chat}
              composer={composer}
              errorBox={errorBox}
              evidenceEntry={evidenceEntry}
              evidenceHidden={evidenceHidden}
              onToggleEvidence={() => setEvidenceHidden(!evidenceHidden)}
              onShowEvidence={showEvidence}
              onNewChat={() => changeChat()}
              onDecide={decision.open}
              invoices={chatInvoices}
              onApproveInvoice={(id, lines) => void invoices.approve(id, lines)}
              onDismissInvoice={invoices.dismiss}
            />
          ) : (
            <ChatStart
              busy={busy}
              onAsk={(question) => void chat.submit(question)}
              composer={
                <>
                  {errorBox}
                  {composer}
                </>
              }
            />
          )}
        </main>
      </div>

      <PhoneTabBar active="chat" />

      {sheet === 'history' && (
        <PhoneSheet title="Chat history" onClose={() => setSheet(null)}>
          <div className="jt-ask-sheet__history">
            <HistoryList {...historyProps} />
          </div>
        </PhoneSheet>
      )}
      {sheet === 'evidence' && evidenceEntry && (
        <PhoneSheet title="Evidence" onClose={() => setSheet(null)}>
          <div className="jt-ask-sheet__evidence">
            <EvidenceList entry={evidenceEntry} />
          </div>
        </PhoneSheet>
      )}
      <DecisionDialog decision={decision} />
    </JuttiRoot>
  );
}
