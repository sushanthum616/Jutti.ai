/**
 * Conversation state for Ask JUTTI.AI: the active thread, in-memory chat history
 * (kept only while the page is open, as before), the live agent steps of the
 * question in flight, errors and cancel.
 */
import { useEffect, useRef, useState } from 'react';
import {
  applyStepEvent,
  chatHistory,
  streamAssistant,
  type AgentStep,
} from './stream';
import type { AssistantResponse, Recommendation } from '../../types/contracts';

export interface Entry {
  question: string;
  response: AssistantResponse;
  steps: AgentStep[];
  elapsedMs: number;
}
export interface Chat {
  id: number;
  entries: Entry[];
}
export interface Pending {
  question: string;
  steps: AgentStep[];
  startedAt: number;
}

export function useAssistantChat(initialQuestion: string) {
  const [input, setInput] = useState(initialQuestion);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [chats, setChats] = useState<Chat[]>([]);
  const [activeChat, setActiveChat] = useState(1);
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState('');
  const [arrivedRunId, setArrivedRunId] = useState<string | null>(null);
  const nextChat = useRef(2);
  const abortRef = useRef<AbortController | null>(null);
  const mounted = useRef(true);
  const busy = pending !== null;

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      abortRef.current?.abort();
    };
  }, []);

  /** Saves the active thread into history and opens chat `id` (or a new one). */
  function changeChat(id?: number) {
    if (busy) return;
    setChats((previous) => {
      const saved = previous.filter((chat) => chat.id !== activeChat);
      return entries.length ? [...saved, { id: activeChat, entries }] : saved;
    });
    setEntries(id ? (chats.find((chat) => chat.id === id)?.entries ?? []) : []);
    setActiveChat(id ?? nextChat.current++);
    setInput('');
    setError('');
    setArrivedRunId(null);
  }

  const visibleChats: Chat[] = [
    ...chats.filter((chat) => chat.id !== activeChat),
    ...(entries.length ? [{ id: activeChat, entries }] : []),
  ].sort((a, b) => b.id - a.id);

  async function submit(question = input) {
    const q = question.trim();
    if (!q || busy) return;
    setInput(q);
    setError('');
    const startedAt = Date.now();
    let steps: AgentStep[] = [];
    setPending({ question: q, steps, startedAt });
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const response = await streamAssistant(q, {
        signal: controller.signal,
        // This chat's earlier turns, so follow-ups ("and how much of it…") have context.
        history: chatHistory(entries),
        onEvent: (event) => {
          steps = applyStepEvent(steps, event);
          if (mounted.current) setPending({ question: q, steps, startedAt });
        },
      });
      if (!mounted.current) return;
      setEntries((previous) => [
        ...previous,
        { question: q, response, steps, elapsedMs: Date.now() - startedAt },
      ]);
      setArrivedRunId(response.run_id);
      // Clear the box only if it still holds this question: a follow-up typed
      // while the agent was answering is kept.
      setInput((current) => (current === q ? '' : current));
    } catch (err) {
      if (mounted.current)
        setError(
          err instanceof Error
            ? err.message
            : 'The assistant could not respond.',
        );
    } finally {
      if (mounted.current) setPending(null);
    }
  }

  function cancel() {
    abortRef.current?.abort();
  }

  /** Replace a recommendation after the service (or demo) records a decision. */
  function updateRecommendation(result: Recommendation) {
    setEntries((previous) =>
      previous.map((entry) =>
        entry.response.recommendation?.id === result.id
          ? {
              ...entry,
              response: { ...entry.response, recommendation: result },
            }
          : entry,
      ),
    );
  }

  return {
    input,
    setInput,
    entries,
    activeChat,
    visibleChats,
    pending,
    busy,
    error,
    arrivedRunId,
    submit,
    cancel,
    changeChat,
    updateRecommendation,
  };
}

export type AssistantChat = ReturnType<typeof useAssistantChat>;
