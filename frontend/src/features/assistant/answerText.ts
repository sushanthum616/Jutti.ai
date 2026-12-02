/**
 * Answers are plain text, but models (the cloud one especially) mark emphasis
 * with **bold** and lay lists out as markdown tables. Only those two are
 * understood: the result is plain data rendered as React text and elements,
 * never HTML, so an answer can't inject markup.
 */
export interface Segment {
  text: string;
  bold: boolean;
}

// **text** on one line, not starting or ending with a space ("a ** b ** c" stays).
const BOLD = /\*\*(?=\S)([^\n]*?\S)\*\*/g;

export function boldSegments(text: string): Segment[] {
  const segments: Segment[] = [];
  let last = 0;
  for (const match of text.matchAll(BOLD)) {
    const start = match.index ?? 0;
    if (start > last)
      segments.push({ text: text.slice(last, start), bold: false });
    segments.push({ text: match[1], bold: true });
    last = start + match[0].length;
  }
  if (last < text.length)
    segments.push({ text: text.slice(last), bold: false });
  return segments.length ? segments : [{ text, bold: false }];
}

/** The answer as a reader sees it, for the Copy button. */
export function plainAnswer(text: string): string {
  return boldSegments(text)
    .map((segment) => segment.text)
    .join('');
}

export type Block =
  | { kind: 'text'; text: string }
  | { kind: 'table'; header: string[]; rows: string[][] };

// |---|:--:| (outer pipes optional, at least two columns).
const SEPARATOR = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/;

function cells(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim());
}

/** A markdown table that starts at line `start`, or null; `end` is the line after it. */
function tableAt(lines: string[], start: number) {
  const header = cells(lines[start]);
  if (!lines[start].includes('|') || header.length < 2) return null;
  if (!SEPARATOR.test(lines[start + 1] ?? '')) return null;
  let end = start + 2;
  while (end < lines.length && lines[end].includes('|') && lines[end].trim())
    end++;
  const rows = lines.slice(start + 2, end).map((line) => {
    const row = cells(line).slice(0, header.length);
    return [...row, ...Array(header.length - row.length).fill('')];
  });
  return { header, rows, end };
}

/** The answer split into text and tables, in order. */
export function answerBlocks(text: string): Block[] {
  const lines = text.split('\n');
  const offsets = lines.map((_, i) =>
    lines.slice(0, i).reduce((sum, line) => sum + line.length + 1, 0),
  );
  const blocks: Block[] = [];
  let textStart = 0;
  for (let i = 0; i < lines.length; i++) {
    const table = tableAt(lines, i);
    if (!table) continue;
    if (offsets[i] > textStart)
      blocks.push({ kind: 'text', text: text.slice(textStart, offsets[i]) });
    blocks.push({ kind: 'table', header: table.header, rows: table.rows });
    const last = table.end - 1;
    textStart = offsets[last] + lines[last].length;
    i = last;
  }
  if (textStart < text.length)
    blocks.push({ kind: 'text', text: text.slice(textStart) });
  return blocks.length ? blocks : [{ kind: 'text', text }];
}
