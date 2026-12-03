/**
 * Spreadsheet attachments: POST /agent/files (agents/files/routes.py). The file
 * goes as base64 JSON, like invoice photos. The agent keeps it in memory for a
 * couple of hours and returns an id the chat sends with each question.
 */
import { z } from 'zod';
import { ApiError, requestAgent } from '../../../services/apiClient';
import { toBase64 } from '../invoice/prepareImage';

/** Same limit as the agent (agents/files/parsing.py MAX_FILE_BYTES). */
export const MAX_FILE_BYTES = 2 * 1024 * 1024;
// Extensions plus MIME types: iOS Files greys out files that match neither.
export const ACCEPTED_FILES =
  '.csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const ACCEPTED_SUFFIX = /\.(csv|xlsx)$/i;

export const uploadedFileSchema = z.object({
  file_id: z.string().uuid(),
  name: z.string(),
  rows: z.number().int().nonnegative(),
  columns: z.array(z.string()),
});
export type UploadedFile = z.infer<typeof uploadedFileSchema>;

/** Why this file can't be sent, checked before uploading; null if it can. */
export function fileProblem(file: File): string | null {
  if (!ACCEPTED_SUFFIX.test(file.name))
    return 'Only CSV and Excel (.xlsx) files can be attached.';
  if (file.size > MAX_FILE_BYTES)
    return 'That file is larger than 2 MB. Export fewer rows or columns.';
  if (file.size === 0) return 'That file is empty.';
  return null;
}

export async function uploadSpreadsheet(
  file: File,
  signal?: AbortSignal,
): Promise<UploadedFile> {
  const problem = fileProblem(file);
  if (problem) throw new ApiError(problem);
  const content = toBase64(new Uint8Array(await file.arrayBuffer()));
  return requestAgent('/agent/files', uploadedFileSchema, {
    method: 'POST',
    body: JSON.stringify({ name: file.name, content }),
    signal,
  }).catch((error: unknown) => {
    // The agent explains a file it can't read ("needs a header row…").
    if (error instanceof ApiError && typeof error.detail === 'string')
      throw new ApiError(error.detail, error.status, error.detail);
    throw error;
  });
}
