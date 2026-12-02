import { describe, expect, it } from 'vitest';
import {
  answerBlocks,
  boldSegments,
  numberTokens,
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

describe('answerBlocks', () => {
  const table = [
    '| Ingredient | Short by |',
    '|------------|----------|',
    '| **Papadum** | 500 grams |',
    '| Onion | 2,330 grams |',
  ].join('\n');

  it('keeps an answer without a table as one text block', () => {
    expect(answerBlocks('Sales were $27.00.')).toEqual([
      { kind: 'text', text: 'Sales were $27.00.' },
    ]);
  });

  it('turns a markdown table into header and rows, keeping the text around it', () => {
    expect(
      answerBlocks(`4 items run short:\n\n${table}\n\nOrder soon.`),
    ).toEqual([
      { kind: 'text', text: '4 items run short:\n\n' },
      {
        kind: 'table',
        header: ['Ingredient', 'Short by'],
        rows: [
          ['**Papadum**', '500 grams'],
          ['Onion', '2,330 grams'],
        ],
      },
      { kind: 'text', text: '\n\nOrder soon.' },
    ]);
  });

  it('accepts alignment colons and missing outer pipes', () => {
    const blocks = answerBlocks('A | B\n:--|--:\n1 | 2');
    expect(blocks).toEqual([
      { kind: 'table', header: ['A', 'B'], rows: [['1', '2']] },
    ]);
  });

  it('pads short rows and trims long ones to the header', () => {
    const blocks = answerBlocks('| A | B |\n|---|---|\n| 1 |\n| 1 | 2 | 3 |');
    expect(blocks[0]).toEqual({
      kind: 'table',
      header: ['A', 'B'],
      rows: [
        ['1', ''],
        ['1', '2'],
      ],
    });
  });

  it.each([
    ['pipes without a separator line', '| not | a table |\n| just | text |'],
    ['a single pipe line', 'Choose a | b'],
  ])('leaves %s as text', (_, text) => {
    expect(answerBlocks(text)).toEqual([{ kind: 'text', text }]);
  });
});

describe('numberTokens', () => {
  const kinds = (text: string) =>
    numberTokens(text)
      .filter((t) => t.kind !== 'text')
      .map((t) => [t.kind, t.text]);

  it('marks money, percentages and counts with a unit', () => {
    expect(
      kinds('This week $1,050.60 from 30 orders, 13.7% of 10,100 grams.'),
    ).toEqual([
      ['number', '$1,050.60'],
      ['number', '30 orders'],
      ['number', '13.7%'],
      ['number', '10,100 grams'],
    ]);
  });

  it('colours signed changes: plus is up, minus is down', () => {
    expect(
      kinds('Up +$126.35 (+13.7%); today -$136.70 (−45.2%), (-3.7%).'),
    ).toEqual([
      ['up', '+$126.35'],
      ['up', '+13.7%'],
      ['down', '-$136.70'],
      ['down', '−45.2%'],
      ['down', '-3.7%'],
    ]);
  });

  it('keeps the text around the numbers, so joining gives the original back', () => {
    const text = 'Sales were $27.00 (+5%) on Nov 23, 2026.';
    expect(
      numberTokens(text)
        .map((t) => t.text)
        .join(''),
    ).toBe(text);
  });

  it.each([
    ['dates', 'Nov 23 – Nov 29, 2026'],
    ['ISO dates', '2026-11-23 to 2026-11-29'],
    ['links', 'https://example.com/rice-50%25-off?price=$31.99'],
    ['bare numbers', 'Rank 1 and 2'],
  ])('leaves %s alone', (_, text) => {
    expect(kinds(text)).toEqual([]);
  });
});
