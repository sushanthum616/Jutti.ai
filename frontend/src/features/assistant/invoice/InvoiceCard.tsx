/**
 * One invoice in the thread: the photo the manager sent, then the agent's
 * proposal as an editable Approve card. Nothing is saved until "Add to stock";
 * every line can be unticked or its grams changed first.
 */
import { useState } from 'react';
import { JTile } from '../icons';
import { UserBubble } from '../Message';
import type { ApprovedLine, Proposal, ProposalLine } from './invoiceApi';
import type { InvoiceItem } from './useInvoices';
import { validGrams } from './grams';
import './invoice.css';

const formatGrams = (grams: string) =>
  `${Number(grams).toLocaleString('en-US', { maximumFractionDigits: 4 })} g`;
const money = (amount: string) =>
  `$${Number(amount).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const RESULT_ICON = {
  recorded: '✓',
  already_recorded: '↺',
  failed: '✕',
} as const;

interface Draft {
  include: boolean;
  grams: string;
}

function initialDrafts(lines: ProposalLine[]): Record<number, Draft> {
  return Object.fromEntries(
    lines.map((line) => [
      line.line,
      { include: line.status === 'ready', grams: line.grams ?? '' },
    ]),
  );
}

interface InvoiceCardProps {
  item: InvoiceItem;
  onApprove: (lines: ApprovedLine[]) => void;
  onDismiss: () => void;
}

export function InvoiceCard({ item, onApprove, onDismiss }: InvoiceCardProps) {
  return (
    <div className="jt-ask-conv__pair">
      <UserBubble text={`Invoice photo: ${item.fileName}`} />
      <div className="jt-ask-turn">
        <JTile variant="avatar" />
        <div className="jt-ask-turn__body">
          {item.stage === 'reading' && (
            <p className="jt-inv-status" role="status">
              Reading the invoice…
            </p>
          )}
          {item.stage === 'failed' && (
            <div className="jt-ask-error" role="alert">
              {item.error}
            </div>
          )}
          {item.stage === 'dismissed' && (
            <p className="jt-inv-status">
              Invoice discarded. Nothing was saved.
            </p>
          )}
          {item.proposal &&
            (item.stage === 'review' || item.stage === 'applying') && (
              <ReviewCard
                proposal={item.proposal}
                applying={item.stage === 'applying'}
                error={item.error}
                onApprove={onApprove}
                onDismiss={onDismiss}
              />
            )}
          {item.stage === 'done' && item.proposal && item.result && (
            <ResultCard
              item={item}
              onRetry={() => item.approved && onApprove(item.approved)}
            />
          )}
        </div>
      </div>
    </div>
  );
}

function ReviewCard({
  proposal,
  applying,
  error,
  onApprove,
  onDismiss,
}: {
  proposal: Proposal;
  applying: boolean;
  error?: string;
  onApprove: (lines: ApprovedLine[]) => void;
  onDismiss: () => void;
}) {
  const [drafts, setDrafts] = useState(() => initialDrafts(proposal.lines));
  const { invoice } = proposal;
  const approved: ApprovedLine[] = proposal.lines.flatMap((line) => {
    const draft = drafts[line.line];
    return line.ingredient_id && draft.include && validGrams(draft.grams)
      ? [
          {
            line: line.line,
            ingredient_id: line.ingredient_id,
            grams: draft.grams.trim(),
          },
        ]
      : [];
  });
  const change = (line: number, next: Partial<Draft>) =>
    setDrafts((all) => ({ ...all, [line]: { ...all[line], ...next } }));

  return (
    <section className="jt-ask-rec jt-inv" aria-label="Delivery to approve">
      <div className="jt-ask-rec__head">
        <span className="jt-ask-rec__eyebrow">Delivery to approve</span>
        <span className="jt-ask-rec__status">Not saved yet</span>
      </div>
      <h3 className="jt-ask-rec__title">
        {invoice.supplier} · {invoice.invoice_number}
      </h3>
      <p className="jt-ask-rec__detail">
        {invoice.invoice_date} · {proposal.summary}
      </p>
      {proposal.checks.length > 0 && (
        <div className="jt-inv-checks" role="alert">
          <strong>Check this invoice:</strong>
          <ul>
            {proposal.checks.map((check) => (
              <li key={check}>{check}</li>
            ))}
          </ul>
        </div>
      )}
      <ul className="jt-inv-lines">
        {proposal.lines.map((line) => (
          <LineRow
            key={line.line}
            line={line}
            draft={drafts[line.line]}
            disabled={applying}
            onChange={(next) => change(line.line, next)}
          />
        ))}
      </ul>
      {error && (
        <div className="jt-ask-error" role="alert">
          {error} Nothing was added for lines that failed; you can try again.
        </div>
      )}
      <div className="jt-ask-rec__actions">
        <button
          type="button"
          className="jt-ask-btn jt-ask-btn--gloss"
          disabled={applying || approved.length === 0}
          onClick={() => onApprove(approved)}
        >
          {applying
            ? 'Adding to stock…'
            : `Add ${approved.length} line${approved.length === 1 ? '' : 's'} to stock`}
        </button>
        <button
          type="button"
          className="jt-ask-btn jt-ask-btn--text"
          disabled={applying}
          onClick={onDismiss}
        >
          Discard
        </button>
      </div>
      <p className="jt-invoice-foot">
        Read by {proposal.model} in {proposal.seconds.toFixed(1)} s. Ingredients
        and grams are worked out in code; check them before adding.
      </p>
    </section>
  );
}

function LineRow({
  line,
  draft,
  disabled,
  onChange,
}: {
  line: ProposalLine;
  draft: Draft;
  disabled: boolean;
  onChange: (next: Partial<Draft>) => void;
}) {
  const stockable = line.ingredient_id !== null;
  const name = line.ingredient_name ?? 'Not a stock item';
  const gramsOk = validGrams(draft.grams);
  return (
    <li className={`jt-inv-line ${stockable ? '' : 'jt-inv-line--skip'}`}>
      <input
        type="checkbox"
        className="jt-inv-line__tick"
        aria-label={`Add ${name} to stock`}
        checked={stockable && draft.include}
        disabled={disabled || !stockable || !gramsOk}
        onChange={(event) => onChange({ include: event.target.checked })}
      />
      <div className="jt-inv-line__what">
        <span className="jt-inv-line__invoice">
          {line.description} · {line.quantity} {line.unit} ·{' '}
          {money(line.line_total)}
        </span>
        <span className="jt-inv-line__ingredient">
          → {name}
          {line.match === 'suggested' && (
            <span className="jt-inv-tag" title="Picked by the model; check it">
              Suggested
            </span>
          )}
        </span>
        <span className="jt-inv-line__note">{line.conversion}</span>
        {line.price && (
          <span
            className={`jt-inv-price jt-inv-price--${line.price.direction}${line.price.alert ? ' jt-inv-price--alert' : ''}`}
          >
            {line.price.text}
          </span>
        )}
      </div>
      {stockable && (
        <label className="jt-inv-line__grams">
          <input
            inputMode="decimal"
            aria-label={`Grams of ${name}`}
            aria-invalid={draft.grams !== '' && !gramsOk}
            value={draft.grams}
            disabled={disabled}
            placeholder="grams"
            onChange={(event) => {
              const grams = event.target.value;
              // Typing a weight for a line that had none ticks it.
              onChange(
                validGrams(grams) && !line.grams
                  ? { grams, include: true }
                  : validGrams(grams)
                    ? { grams }
                    : { grams, include: false },
              );
            }}
          />
          <span aria-hidden="true">g</span>
        </label>
      )}
    </li>
  );
}

function ResultCard({
  item,
  onRetry,
}: {
  item: InvoiceItem;
  onRetry: () => void;
}) {
  const { proposal, result } = item;
  if (!proposal || !result) return null;
  const allAdded = result.failed === 0;
  const noneAdded = result.recorded === 0;
  const allAlready = allAdded && noneAdded && result.already_recorded > 0;
  const statusText = allAlready
    ? 'Already in stock'
    : allAdded
      ? 'Added to stock'
      : noneAdded && result.already_recorded === 0
        ? 'Not added'
        : 'Partly added';
  return (
    <section className="jt-ask-rec jt-inv" aria-label="Delivery result">
      <div className="jt-ask-rec__head">
        <span className="jt-ask-rec__eyebrow">Delivery</span>
        <span
          className={`jt-ask-rec__status ${allAdded ? 'jt-ask-rec__status--approved' : statusText === 'Not added' ? 'jt-inv-status--none' : ''}`}
        >
          {statusText}
        </span>
      </div>
      <h3 className="jt-ask-rec__title">
        {proposal.invoice.supplier} · {proposal.invoice.invoice_number}
      </h3>
      <p className="jt-ask-rec__detail">{result.summary}</p>
      <ul className="jt-inv-results">
        {result.results.map((row) => (
          <li
            key={row.line}
            className={`jt-inv-result jt-inv-result--${row.status}`}
          >
            <span aria-hidden="true">{RESULT_ICON[row.status]}</span>{' '}
            {row.ingredient_name ?? `Line ${row.line}`}{' '}
            {row.status === 'recorded'
              ? `+${formatGrams(row.grams)}`
              : row.status === 'already_recorded'
                ? `${formatGrams(row.grams)} already added from this invoice earlier; not added again`
                : `not added: ${row.detail}`}
          </li>
        ))}
      </ul>
      {!allAdded && item.approved && (
        <div className="jt-ask-rec__actions">
          <button
            type="button"
            className="jt-ask-btn jt-ask-btn--pill"
            onClick={onRetry}
          >
            Try again
          </button>
          <span className="jt-invoice-foot">
            Lines already added won&rsquo;t be added twice.
          </span>
        </div>
      )}
    </section>
  );
}
