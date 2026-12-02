/**
 * Answers are plain text, but models (the cloud one especially) mark emphasis
 * with **bold**. Only that one marker is understood: the result is plain
 * segments rendered as React text, never HTML, so an answer can't inject markup.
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
