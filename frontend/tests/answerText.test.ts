import { describe, expect, it } from 'vitest';
import {
  boldSegments,
  plainAnswer,
} from '../src/features/assistant/answerText';

describe('boldSegments', () => {
  it('returns plain text as one segment', () => {
    expect(boldSegments('Sales were $27.00.')).toEqual([
      { text: 'Sales were $27.00.', bold: false },
    ]);
  });

  it('turns **text** into bold segments without the asterisks', () => {
    expect(boldSegments('**This week:** 2 reviews, **3.5 stars**.')).toEqual([
      { text: 'This week:', bold: true },
      { text: ' 2 reviews, ', bold: false },
      { text: '3.5 stars', bold: true },
      { text: '.', bold: false },
    ]);
  });

  it('keeps line breaks around bold text', () => {
    expect(boldSegments('Draft:\n**Reply (not posted):**\nThanks.')).toEqual([
      { text: 'Draft:\n', bold: false },
      { text: 'Reply (not posted):', bold: true },
      { text: '\nThanks.', bold: false },
    ]);
  });

  it.each([
    ['an unmatched pair', 'Price **up 10%'],
    ['empty markers', 'a **** b'],
    ['markers with inner spaces', 'a ** b ** c'],
    ['bold across lines', '**one\ntwo**'],
    ['a single star', '5 * 3 = 15'],
  ])('leaves %s as written', (_, text) => {
    expect(boldSegments(text)).toEqual([{ text, bold: false }]);
  });
});

describe('plainAnswer', () => {
  it('is the answer without bold markers, for copying', () => {
    expect(plainAnswer('**Maya, 2 stars:** slow order')).toBe(
      'Maya, 2 stars: slow order',
    );
  });
});
