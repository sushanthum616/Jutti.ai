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

export interface NumberToken {
  text: string;
  /** number: money, a percentage or a count with its unit; up / down: a signed change. */
  kind: 'text' | 'number' | 'up' | 'down';
}

const AMOUNT = String.raw`\d[\d,]*(?:\.\d+)?`;
const UNITS = String.raw`(?:orders?|grams?|g|kg|portions?|units?|items?|reviews?|stars?|dishes|sold)\b`;
// Order matters: a link is skipped whole, a signed change wins over plain money.
const NUMBER = new RegExp(
  [
    String.raw`(?<link>https?:\/\/\S+)`,
    String.raw`(?<signed>(?<![\w$])[+\-−](?:\$${AMOUNT}|${AMOUNT}%))`,
    String.raw`(?<money>(?<![\w])\$${AMOUNT})`,
    String.raw`(?<percent>(?<![\w.,])${AMOUNT}%)`,
    String.raw`(?<count>(?<![\w.,$])${AMOUNT}\s?${UNITS})`,
  ].join('|'),
  'g',
);

/** Text split into plain text and numbers to highlight: the parts join back to the text. */
export function numberTokens(text: string): NumberToken[] {
  const tokens: NumberToken[] = [];
  let last = 0;
  for (const match of text.matchAll(NUMBER)) {
    const groups = match.groups ?? {};
    if (groups.link) continue;
    const start = match.index ?? 0;
    if (start > last)
      tokens.push({ text: text.slice(last, start), kind: 'text' });
    const kind = groups.signed
      ? match[0].startsWith('+')
        ? 'up'
        : 'down'
      : 'number';
    tokens.push({ text: match[0], kind });
    last = start + match[0].length;
  }
  if (last < text.length) tokens.push({ text: text.slice(last), kind: 'text' });
  return tokens.length ? tokens : [{ text, kind: 'text' }];
}
