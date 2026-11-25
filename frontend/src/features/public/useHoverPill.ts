import {
  useCallback,
  useState,
  type CSSProperties,
  type SyntheticEvent,
} from 'react';

/**
 * "Liquid glass" hover pill that slides between the items of a group
 * (Landing nav, Auth CTA bar, Auth sign-in tiles). Same mechanics as the design:
 * on enter/focus, measure the item (offsetLeft/Top/Width/Height) and move one
 * absolutely-positioned pill there; on leave, shrink it to .85 and fade it out.
 * The geometry is dynamic, so it is handed to CSS as custom properties.
 */
type Rect = { x: number; y: number; w: number; h: number; i: number };

export type HoverPill = {
  /** Handlers for item `i` (spread onto the item: onMouseEnter + onFocus). */
  itemProps: (i: number) => {
    onMouseEnter: (e: SyntheticEvent<HTMLElement>) => void;
    onFocus: (e: SyntheticEvent<HTMLElement>) => void;
  };
  /** onMouseLeave for the group container. */
  leave: () => void;
  /** Inline custom properties for the pill element. */
  pillStyle: CSSProperties;
  /** The pill is visible. */
  isOn: boolean;
  /** Item `i` is the one under the pill. */
  isHovered: (i: number) => boolean;
};

export function useHoverPill(
  initial: Rect = { x: 0, y: 0, w: 0, h: 0, i: -1 },
): HoverPill {
  const [rect, setRect] = useState<Rect>(initial);
  const [isOn, setOn] = useState(false);

  const enter = useCallback((e: SyntheticEvent<HTMLElement>, i: number) => {
    const el = e.currentTarget;
    setRect({
      x: el.offsetLeft,
      y: el.offsetTop,
      w: el.offsetWidth,
      h: el.offsetHeight,
      i,
    });
    setOn(true);
  }, []);

  const itemProps = useCallback(
    (i: number) => ({
      onMouseEnter: (e: SyntheticEvent<HTMLElement>) => enter(e, i),
      onFocus: (e: SyntheticEvent<HTMLElement>) => enter(e, i),
    }),
    [enter],
  );

  const pillStyle = {
    '--pill-x': `${rect.x}px`,
    '--pill-y': `${rect.y}px`,
    '--pill-w': `${rect.w}px`,
    '--pill-h': `${rect.h}px`,
    '--pill-scale': isOn ? 1 : 0.85,
    '--pill-opacity': isOn ? 1 : 0,
  } as CSSProperties;

  return {
    itemProps,
    leave: () => setOn(false),
    pillStyle,
    isOn,
    isHovered: (i: number) => isOn && rect.i === i,
  };
}
