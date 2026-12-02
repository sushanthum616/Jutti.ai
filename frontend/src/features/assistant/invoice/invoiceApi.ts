/**
 * Invoice delivery: POST /agent/invoices/read and /agent/invoices/apply.
 * Contract: docs/invoice-delivery-contract.md. Reading saves nothing; only
 * apply (the manager's Approve) adds stock, one receipt per approved line.
 */
import { z } from 'zod';
import { ApiError, requestAgent } from '../../../services/apiClient';

const decimalText = z.string().regex(/^-?\d+(\.\d+)?$/);

export const proposalLineSchema = z.object({
  line: z.number().int().positive(),
  description: z.string(),
  quantity: decimalText,
  unit: z.string(),
  unit_price: decimalText,
  line_total: decimalText,
  match: z.enum(['matched', 'suggested', 'none']),
  ingredient_id: z.number().int().positive().nullable(),
  ingredient_name: z.string().nullable(),
  grams: decimalText.nullable(),
  conversion: z.string(),
  status: z.enum(['ready', 'needs_quantity', 'skip']),
  // This line's price per kg vs the ingredient's cost on file. Null when there
  // is no cost on file or no weight; missing from agents older than the check.
  price: z
    .object({
      invoice_per_kg: decimalText,
      on_file_per_kg: decimalText,
      change_percent: decimalText,
      direction: z.enum(['up', 'down', 'same']),
      alert: z.boolean(),
      text: z.string(),
    })
    .nullable()
    .optional(),
});

export const proposalSchema = z.object({
  proposal_id: z.string(),
  invoice: z.object({
    supplier: z.string(),
    invoice_number: z.string(),
    invoice_date: z.string(),
    subtotal: decimalText.nullable(),
    tax: decimalText.nullable(),
    total: decimalText,
  }),
  lines: z.array(proposalLineSchema),
  checks: z.array(z.string()),
  summary: z.string(),
  model: z.string(),
  seconds: z.number(),
});

export const applyResultSchema = z.object({
  recorded: z.number().int(),
  already_recorded: z.number().int(),
  failed: z.number().int(),
  results: z.array(
    z.object({
      line: z.number().int(),
      ingredient_name: z.string().nullable(),
      grams: z.string(),
      status: z.enum(['recorded', 'already_recorded', 'failed']),
      detail: z.string().nullable(),
    }),
  ),
  summary: z.string(),
});

export type Proposal = z.infer<typeof proposalSchema>;
export type ProposalLine = z.infer<typeof proposalLineSchema>;
export type ApplyResult = z.infer<typeof applyResultSchema>;
export interface ApprovedLine {
  line: number;
  ingredient_id: number;
  grams: string;
}

/** The agent's own explanation (e.g. "I couldn't read an invoice…") when it sent one. */
function withAgentDetail(error: unknown): never {
  if (error instanceof ApiError && typeof error.detail === 'string')
    throw new ApiError(error.detail, error.status, error.detail);
  throw error;
}

export async function readInvoice(
  image: { base64: string; mediaType: 'image/jpeg' | 'image/png' },
  signal?: AbortSignal,
): Promise<Proposal> {
  return requestAgent('/agent/invoices/read', proposalSchema, {
    method: 'POST',
    body: JSON.stringify({ image: image.base64, media_type: image.mediaType }),
    signal,
  }).catch(withAgentDetail);
}

export async function applyInvoice(
  proposal: Proposal,
  lines: ApprovedLine[],
  signal?: AbortSignal,
): Promise<ApplyResult> {
  return requestAgent('/agent/invoices/apply', applyResultSchema, {
    method: 'POST',
    body: JSON.stringify({
      proposal_id: proposal.proposal_id,
      supplier: proposal.invoice.supplier,
      invoice_number: proposal.invoice.invoice_number,
      lines,
    }),
    signal,
  }).catch(withAgentDetail);
}
