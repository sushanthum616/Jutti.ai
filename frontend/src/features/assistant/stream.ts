/**
 * Live agent progress: reads POST /agent/query/stream (NDJSON, #177).
 * Contract: docs/agent-stream-api-contract.md. In demo mode the scripted
 * `askAssistant` answers instead and no steps are reported (none are invented).
 */
import { z } from 'zod';
import { askAssistant } from './api';
import { roleForTool, type Role } from './specialists';
import {
  AGENT_TIMEOUT_MS,
  ApiError,
  isAgentDemo,
} from '../../services/apiClient';
import { assistantSchema, type AssistantResponse } from '../../types/contracts';

const agentBaseUrl = (
  import.meta.env.VITE_AGENT_BASE_URL || 'http://localhost:8001/api/v1'
).replace(/\/$/, '');

const stepStatusSchema = z.enum(['done', 'unavailable', 'invalid_request']);

export const streamEventSchema = z.discriminatedUnion('type', [
  z.object({ type: z.literal('run_started'), run_id: z.string() }),
  z.object({
    type: z.literal('step_started'),
    run_id: z.string(),
    step_id: z.string(),
    tool: z.string(),
    label: z.string(),
    // Added after #177; optional so an older agent still streams.
    role: z.enum(['orchestrator', 'inventory', 'analyst']).optional(),
  }),
  z.object({
    type: z.literal('step_finished'),
    run_id: z.string(),
    step_id: z.string(),
    tool: z.string(),
    status: stepStatusSchema,
  }),
  z.object({
    type: z.literal('answer'),
    run_id: z.string(),
    response: assistantSchema,
  }),
  z.object({
    type: z.literal('error'),
    run_id: z.string(),
    detail: z.string(),
  }),
]);

export type StreamEvent = z.infer<typeof streamEventSchema>;
export type StepStatus = z.infer<typeof stepStatusSchema> | 'running';
export interface AgentStep {
  id: string;
  tool: string;
  label: string;
  role: Role;
  status: StepStatus;
}

/** Pure reducer: the step list after one stream event. */
export function applyStepEvent(
  steps: readonly AgentStep[],
  event: StreamEvent,
): AgentStep[] {
  if (event.type === 'step_started')
    return [
      ...steps,
      {
        id: event.step_id,
        tool: event.tool,
        label: event.label,
        role: event.role ?? roleForTool(event.tool),
        status: 'running',
      },
    ];
  if (event.type === 'step_finished')
    return steps.map((step) =>
      step.id === event.step_id ? { ...step, status: event.status } : step,
    );
  return [...steps];
}

const DROPPED =
  'The connection to the assistant dropped before it answered. Please try again.';
const BAD_FORMAT =
  'The server response does not match the agreed data format. Please contact your backend teammate.';

/** Same wording as requestAgent in services/apiClient.ts. */
function httpErrorMessage(status: number) {
  if (status === 503)
    return 'The assistant is unavailable right now (503). Please try again.';
  if (status === 429)
    return 'The assistant is busy (429). Please try again in a moment.';
  if (status === 410)
    return 'The attached file has expired. Please attach it again.';
  if (status === 404)
    return 'The requested resource or endpoint was not found (404).';
  if (status === 401)
    return 'Please sign in through your team’s authentication service.';
  return `The service returned an error (${status}). Please try again.`;
}

function parseLine(line: string): StreamEvent {
  let raw: unknown;
  try {
    raw = JSON.parse(line);
  } catch {
    throw new ApiError(BAD_FORMAT);
  }
  const parsed = streamEventSchema.safeParse(raw);
  if (!parsed.success) throw new ApiError(BAD_FORMAT);
  return parsed.data;
}

/** Reads NDJSON lines until an answer (returned) or error (thrown) arrives. */
async function readEvents(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: StreamEvent) => void,
): Promise<AssistantResponse> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newline: number;
    while ((newline = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, newline).trim();
      buffer = buffer.slice(newline + 1);
      if (!line) continue;
      const event = parseLine(line);
      onEvent(event);
      if (event.type === 'answer') {
        void reader.cancel().catch(() => undefined);
        return event.response;
      }
      if (event.type === 'error') {
        void reader.cancel().catch(() => undefined);
        throw new ApiError(event.detail);
      }
    }
  }
  throw new ApiError(DROPPED);
}

/*
 * Follow-ups: the agent keeps no conversation state, so each question carries the
 * chat's most recent turns as plain text. Same limits as the agent's QueryRequest
 * (agents/schemas/assistant.py): older turns are dropped, long answers shortened.
 */
export const MAX_HISTORY_TURNS = 4;
export const MAX_ANSWER_CHARS = 4000;

export interface HistoryTurn {
  question: string;
  answer: string;
}

/** The last turns of a chat as {question, answer}, oldest first, within the agent's limits. */
export function chatHistory(
  entries: ReadonlyArray<{ question: string; response: { answer: string } }>,
): HistoryTurn[] {
  return entries
    .map((entry) => ({
      question: entry.question.trim(),
      answer: entry.response.answer.trim().slice(0, MAX_ANSWER_CHARS),
    }))
    .filter((turn) => turn.question && turn.answer)
    .slice(-MAX_HISTORY_TURNS);
}

export interface StreamOptions {
  signal?: AbortSignal;
  onEvent?: (event: StreamEvent) => void;
  /** Earlier turns of this chat (see chatHistory); empty for a new chat. */
  history?: HistoryTurn[];
  /** The chat's attached spreadsheet (POST /agent/files), if any. */
  fileId?: string | null;
}

/** Ask the agent and report its live steps. Resolves with the /agent/query-shaped answer. */
export async function streamAssistant(
  question: string,
  {
    signal,
    onEvent = () => undefined,
    history = [],
    fileId = null,
  }: StreamOptions = {},
): Promise<AssistantResponse> {
  if (isAgentDemo) return askAssistant(question, signal);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), AGENT_TIMEOUT_MS);
  const onAbort = () => controller.abort();
  signal?.addEventListener('abort', onAbort, { once: true });
  if (signal?.aborted) controller.abort();
  try {
    const response = await fetch(`${agentBaseUrl}/agent/query/stream`, {
      method: 'POST',
      credentials: 'omit',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(
        fileId ? { question, history, file_id: fileId } : { question, history },
      ),
      signal: controller.signal,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new ApiError(
        httpErrorMessage(response.status),
        response.status,
        body?.detail,
      );
    }
    if (!response.body) throw new ApiError(DROPPED);
    return await readEvents(response.body, onEvent);
  } catch (error) {
    if (controller.signal.aborted)
      throw new ApiError(
        signal?.aborted
          ? 'The assistant request was cancelled.'
          : 'The assistant did not respond within 90 seconds. Please try again.',
      );
    if (error instanceof ApiError) throw error;
    throw new ApiError(
      'Unable to connect to the assistant service. Check that the agent is running and try again.',
    );
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener('abort', onAbort);
  }
}
