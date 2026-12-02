/**
 * Invoice photos in the chat: read → review (manager edits) → applying → done.
 * Each invoice belongs to the chat it was taken in and sits after the answers
 * that existed then, so the thread keeps its order. Kept in memory, like chats.
 */
import { useEffect, useRef, useState } from 'react';
import {
  applyInvoice,
  readInvoice,
  type ApplyResult,
  type ApprovedLine,
  type Proposal,
} from './invoiceApi';
import { prepareImage } from './prepareImage';

export type InvoiceStage =
  'reading' | 'review' | 'applying' | 'done' | 'failed' | 'dismissed';

export interface InvoiceItem {
  id: string;
  chatId: number;
  afterEntries: number;
  fileName: string;
  stage: InvoiceStage;
  proposal?: Proposal;
  result?: ApplyResult;
  /** The lines last sent to stock, for Try again (same keys, so no double stock). */
  approved?: ApprovedLine[];
  error?: string;
}

const message = (error: unknown, fallback: string) =>
  error instanceof Error && error.message ? error.message : fallback;

export function useInvoices() {
  const [items, setItems] = useState<InvoiceItem[]>([]);
  const mounted = useRef(true);
  const nextId = useRef(1);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const update = (id: string, change: Partial<InvoiceItem>) => {
    if (mounted.current)
      setItems((all) =>
        all.map((item) => (item.id === id ? { ...item, ...change } : item)),
      );
  };

  async function start(file: File, chatId: number, afterEntries: number) {
    const id = `invoice-${nextId.current++}`;
    setItems((all) => [
      ...all,
      { id, chatId, afterEntries, fileName: file.name, stage: 'reading' },
    ]);
    try {
      const proposal = await readInvoice(await prepareImage(file));
      update(id, { stage: 'review', proposal });
    } catch (error) {
      update(id, {
        stage: 'failed',
        error: message(error, 'The invoice could not be read.'),
      });
    }
  }

  async function approve(id: string, lines: ApprovedLine[]) {
    const item = items.find((candidate) => candidate.id === id);
    if (!item?.proposal || !lines.length) return;
    update(id, { stage: 'applying', error: undefined, approved: lines });
    try {
      const result = await applyInvoice(item.proposal, lines);
      update(id, { stage: 'done', result });
    } catch (error) {
      // Back to review: retrying is safe (the agent sends the same receipt keys).
      update(id, {
        stage: 'review',
        error: message(error, 'Stock could not be updated. Nothing was saved.'),
      });
    }
  }

  function dismiss(id: string) {
    update(id, { stage: 'dismissed' });
  }

  const reading = items.some((item) => item.stage === 'reading');
  const forChat = (chatId: number) =>
    items.filter((item) => item.chatId === chatId);

  return { items, reading, start, approve, dismiss, forChat };
}

export type Invoices = ReturnType<typeof useInvoices>;
