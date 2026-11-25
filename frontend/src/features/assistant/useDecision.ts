/**
 * Approve / Modify / Dismiss a recommendation, always behind a confirmation dialog.
 * Calls `decide` exactly as the previous Assistant page did (demo: session only).
 */
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { decide } from './api';
import type { Decision, Recommendation } from '../../types/contracts';

export interface DecisionTarget {
  recommendation: Recommendation;
  status: Decision['status'];
}

export function useDecision(onRecorded: (result: Recommendation) => void) {
  const [target, setTarget] = useState<DecisionTarget | null>(null);
  const [quantity, setQuantity] = useState('10');
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const abortRef = useRef<AbortController | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      abortRef.current?.abort();
    };
  }, []);

  function open(recommendation: Recommendation, status: Decision['status']) {
    setTarget({ recommendation, status });
    setQuantity(String(recommendation.suggested_quantity));
    setNote('');
    setError('');
  }

  function close() {
    if (!saving) setTarget(null);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!target || saving) return;
    const modified = target.status === 'modified';
    if (
      modified &&
      (!Number.isFinite(Number(quantity)) || Number(quantity) <= 0)
    ) {
      setError('Enter a quantity greater than zero.');
      return;
    }
    setSaving(true);
    setError('');
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const result = await decide(
        target.recommendation.id,
        {
          status: target.status,
          note,
          quantity: modified ? Number(quantity) : undefined,
        },
        controller.signal,
      );
      if (!mounted.current) return;
      onRecorded(result);
      setTarget(null);
    } catch (err) {
      if (mounted.current)
        setError(
          err instanceof Error ? err.message : 'Unable to record the decision.',
        );
    } finally {
      if (mounted.current) setSaving(false);
    }
  }

  return {
    target,
    quantity,
    setQuantity,
    note,
    setNote,
    saving,
    error,
    open,
    close,
    save,
  };
}

export type DecisionState = ReturnType<typeof useDecision>;
