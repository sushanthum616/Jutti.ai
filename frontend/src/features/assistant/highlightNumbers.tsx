import { Fragment, type ReactNode } from 'react';
import { numberTokens } from './answerText';

const ARROW = { up: '▲', down: '▼' } as const;

/**
 * Numbers in an answer highlighted, signed changes coloured with an arrow:
 * green ▲ for growth (+), red ▼ for decline (−). Tokens come from
 * answerText.ts, so this is React text and elements only, never HTML.
 * `render` draws each piece of text (plain, or faded in word by word).
 */
export function highlightNumbers(
  text: string,
  render: (piece: string) => ReactNode = (piece) => piece,
): ReactNode[] {
  return numberTokens(text).map((token, i) =>
    token.kind === 'text' ? (
      <Fragment key={i}>{render(token.text)}</Fragment>
    ) : (
      <span key={i} className={`jt-num jt-num--${token.kind}`}>
        {token.kind !== 'number' && (
          <span className="jt-num__arrow" aria-hidden="true">
            {ARROW[token.kind]}
          </span>
        )}
        {render(token.text)}
      </span>
    ),
  );
}
