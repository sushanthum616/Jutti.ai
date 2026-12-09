import { useMemo, useState } from 'react';
import { Sheet, SheetModule } from '../../jutti/app';
import {
  INITIAL_WASTE_SESSION,
  WASTE_REASON_LABELS,
  normalizeWasteQuantityPreview,
  prepareWasteSubmit,
  unitSchema,
  type PackageConversionSummary,
  type Unit,
  type WasteActionSession,
  type WasteCommandPayload,
  type WasteReason,
} from '../../types/phaseAContracts';
import type { InvRow } from './inventoryRows';

export type WasteSubmitOutcome =
  | { kind: 'SUCCEEDED'; receiptRef: string; normalizedQuantity: string }
  | {
      kind: 'DUPLICATE_REPLAY';
      receiptRef: string;
      normalizedQuantity: string;
    }
  | { kind: 'INVALID_UNIT'; message: string }
  | { kind: 'INSUFFICIENT_STOCK'; message: string }
  | { kind: 'UNCERTAIN'; message: string }
  | { kind: 'UNAVAILABLE'; message: string };

export interface WasteQuickSheetProps {
  row: InvRow;
  restaurantName: string;
  packageConversion?: PackageConversionSummary | null;
  /** Optional Phase B/C backend submitter. Omitted in Phase A read-only mode. */
  onSubmitWaste?: (
    commandId: string,
    payload: WasteCommandPayload,
    normalizedQuantity: string,
  ) => Promise<WasteSubmitOutcome>;
  onClose: () => void;
}

function defaultOccurredAtLocal(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 16);
}

const ALL_UNITS: ReadonlyArray<Unit> = unitSchema.options;

export function WasteQuickSheet({
  row,
  restaurantName,
  packageConversion = null,
  onSubmitWaste,
  onClose,
}: WasteQuickSheetProps) {
  const parsedBase = unitSchema.safeParse(row.unit.trim().toLowerCase());
  const baseUnit: Unit = parsedBase.success ? parsedBase.data : 'g';

  const [quantityText, setQuantityText] = useState('');
  const [enteredUnit, setEnteredUnit] = useState<Unit>(baseUnit);
  const [reason, setReason] = useState<WasteReason>('spoilage');
  const [occurredAt, setOccurredAt] = useState(defaultOccurredAtLocal);
  const [note, setNote] = useState('');
  const [session, setSession] = useState<WasteActionSession>(
    INITIAL_WASTE_SESSION,
  );

  const conversion = useMemo(
    () =>
      normalizeWasteQuantityPreview({
        restaurantId: row.restaurantId ?? 1,
        ingredientId: row.id,
        quantityText,
        enteredUnit,
        baseUnit,
        packageConversion,
      }),
    [
      row.restaurantId,
      row.id,
      quantityText,
      enteredUnit,
      baseUnit,
      packageConversion,
    ],
  );

  const lockedForRetry =
    session.state === 'UNCERTAIN' || session.state === 'UNAVAILABLE';
  const busy = session.state === 'RECORDING';
  const completed =
    session.state === 'SUCCEEDED' || session.state === 'DUPLICATE_REPLAY';
  const canSubmit =
    Boolean(onSubmitWaste) &&
    !busy &&
    !completed &&
    (lockedForRetry || conversion.ok) &&
    !row.inactive &&
    !row.missing;

  async function submit() {
    if (!onSubmitWaste) return;
    const occurredDate = new Date(occurredAt);
    if (Number.isNaN(occurredDate.getTime()) || occurredDate > new Date()) {
      setSession((prev) => ({
        ...prev,
        state: 'IDLE',
        message: 'Occurrence time must be valid and not in the future.',
      }));
      return;
    }
    const normalized = conversion.ok
      ? conversion.normalizedQuantity
      : session.normalizedQuantity;
    if (!normalized) {
      setSession((prev) => ({
        ...prev,
        state: 'INVALID_UNIT',
        message: conversion.ok ? 'Enter a valid quantity.' : conversion.reason,
      }));
      return;
    }

    const payload: WasteCommandPayload = session.payload ?? {
      restaurantId: row.restaurantId ?? 1,
      ingredientId: row.id,
      quantityText: quantityText.trim(),
      enteredUnit,
      baseUnit,
      reason,
      occurredAtIso: occurredDate.toISOString(),
      note: note.trim(),
    };
    const recording = prepareWasteSubmit(session, payload, normalized);
    setSession(recording);

    try {
      const result = await onSubmitWaste(
        recording.commandId!,
        recording.payload!,
        normalized,
      );
      if (result.kind === 'SUCCEEDED') {
        setSession({
          ...recording,
          state: 'SUCCEEDED',
          normalizedQuantity: result.normalizedQuantity,
          receiptRef: result.receiptRef,
          message: `Recorded ${payload.quantityText} ${payload.enteredUnit} (${result.normalizedQuantity} ${baseUnit}) under ${result.receiptRef}.`,
        });
      } else if (result.kind === 'DUPLICATE_REPLAY') {
        setSession({
          ...recording,
          state: 'DUPLICATE_REPLAY',
          normalizedQuantity: result.normalizedQuantity,
          receiptRef: result.receiptRef,
          message: `Original receipt ${result.receiptRef} returned; no duplicate deduction occurred.`,
        });
      } else if (result.kind === 'INVALID_UNIT') {
        setSession({
          ...recording,
          state: 'INVALID_UNIT',
          message: result.message,
        });
      } else if (result.kind === 'INSUFFICIENT_STOCK') {
        setSession({
          ...recording,
          state: 'INSUFFICIENT_STOCK',
          message: result.message,
        });
      } else if (result.kind === 'UNCERTAIN') {
        setSession({
          ...recording,
          state: 'UNCERTAIN',
          message: result.message,
        });
      } else {
        setSession({
          ...recording,
          state: 'UNAVAILABLE',
          message: result.message,
        });
      }
    } catch {
      setSession({
        ...recording,
        state: 'UNCERTAIN',
        message:
          'Confirmation was interrupted. Retry to check the original request without creating a duplicate.',
      });
    }
  }

  return (
    <Sheet
      open
      onClose={onClose}
      width={500}
      title={`Record waste · ${row.name}`}
      subtitle={`Ingredient #${row.id} · ${restaurantName} · Canonical unit: ${baseUnit}`}
      footer={
        <div className="jt-inv-sheet-actions">
          <button
            type="button"
            className="jt-inv-sheet-close"
            onClick={onClose}
          >
            Close
          </button>
          <button
            type="button"
            className="jt-inv-sheet-submit"
            disabled={!canSubmit}
            onClick={() => void submit()}
          >
            {busy
              ? 'Recording…'
              : lockedForRetry
                ? 'Retry same command'
                : 'Record waste'}
          </button>
        </div>
      }
    >
      <SheetModule className="jt-inv-waste-form">
        <div className="jt-inv-waste-grid">
          <label className="jt-inv-waste-field">
            <span>Quantity</span>
            <input
              type="text"
              inputMode="decimal"
              value={quantityText}
              disabled={lockedForRetry || busy || completed}
              onChange={(e) => setQuantityText(e.target.value)}
              placeholder="e.g. 2.5"
            />
          </label>
          <label className="jt-inv-waste-field">
            <span>Entered unit</span>
            <select
              value={enteredUnit}
              disabled={lockedForRetry || busy || completed}
              onChange={(e) => setEnteredUnit(e.target.value as Unit)}
            >
              {ALL_UNITS.map((u) => (
                <option key={u} value={u}>
                  {u}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="jt-inv-waste-grid">
          <label className="jt-inv-waste-field">
            <span>Reason</span>
            <select
              value={reason}
              disabled={lockedForRetry || busy || completed}
              onChange={(e) => setReason(e.target.value as WasteReason)}
            >
              {(Object.keys(WASTE_REASON_LABELS) as WasteReason[]).map(
                (key) => (
                  <option key={key} value={key}>
                    {WASTE_REASON_LABELS[key]}
                  </option>
                ),
              )}
            </select>
          </label>
          <label className="jt-inv-waste-field">
            <span>Occurred at</span>
            <input
              type="datetime-local"
              value={occurredAt}
              disabled={lockedForRetry || busy || completed}
              onChange={(e) => setOccurredAt(e.target.value)}
            />
          </label>
        </div>

        <label className="jt-inv-waste-field">
          <span>Note (optional)</span>
          <input
            type="text"
            maxLength={500}
            value={note}
            disabled={lockedForRetry || busy || completed}
            onChange={(e) => setNote(e.target.value)}
            placeholder="e.g.Walk-in cooler shelf 2"
          />
        </label>

        {quantityText.trim() !== '' ? (
          <div
            role="status"
            className={
              conversion.ok
                ? 'jt-inv-waste-preview'
                : 'jt-inv-waste-preview jt-inv-waste-preview--warn'
            }
          >
            {conversion.ok ? (
              <>
                Normalized preview:{' '}
                <strong>
                  {conversion.normalizedQuantity} {conversion.baseUnit}
                </strong>{' '}
                (from {quantityText.trim()} {enteredUnit})
              </>
            ) : (
              conversion.reason
            )}
          </div>
        ) : null}

        {session.commandId ? (
          <div className="jt-inv-waste-meta">
            <span>Command ID:</span>{' '}
            <code className="jt-inv-mono">{session.commandId}</code>
          </div>
        ) : null}

        {session.message ? (
          <div
            role={
              session.state === 'INVALID_UNIT' ||
              session.state === 'INSUFFICIENT_STOCK' ||
              session.state === 'UNCERTAIN' ||
              session.state === 'UNAVAILABLE'
                ? 'alert'
                : 'status'
            }
            className="jt-inv-waste-status"
          >
            <strong>{session.state}</strong>: {session.message}
          </div>
        ) : null}
      </SheetModule>

      <p className="jt-inv-sheet-note">
        {onSubmitWaste
          ? 'Historical waste is immutable; corrections use a separate adjustment or reversal.'
          : 'Phase A read-only contract view: waste write endpoints are not enabled in this backend yet. Entered quantities validate against Phase A conversion rules without changing stock.'}
      </p>
    </Sheet>
  );
}
