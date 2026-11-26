import { useState, type KeyboardEvent } from 'react';
import {
  STATUS,
  marginAxis,
  menuTotals,
  ordersMax,
  pct,
  type Dish,
} from './menuModel';

const onKey = (fn: () => void) => (e: KeyboardEvent) => {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    fn();
  }
};

interface ScatterProps {
  dishes: ReadonlyArray<Dish>;
  selectedId: number | null;
  onOpen: (id: number) => void;
}

/** "Popularity vs margin": x = orders, y = margin. Desktop chart + phone tap-to-peek chart. */
export function MenuScatter({ dishes, selectedId, onOpen }: ScatterProps) {
  const thinnest = dishes.reduce(
    (a, d) => (d.margin < a.margin ? d : a),
    dishes[0],
  );
  const [peekId, setPeekId] = useState(thinnest.id);
  const max = ordersMax(dishes);
  const { lo, hi, mid } = marginAxis(dishes);
  const avgSold = menuTotals(dishes).sold / dishes.length;
  const avgMargin = dishes.reduce((a, d) => a + d.margin, 0) / dishes.length;
  const X = (v: number) => 48 + (v / max) * 532;
  const Y = (m: number) => 280 - ((m - lo) / (hi - lo)) * 260;
  const PX = (v: number) => 34 + (v / max) * 294;
  const PY = (m: number) => 228 - ((m - lo) / (hi - lo)) * 208;
  const qx = X(avgSold);
  const qy = Y(avgMargin);
  const pqx = PX(avgSold);
  const pqy = PY(avgMargin);
  const stars = dishes.filter((d) => d.status === 'Star').map((d) => d.name);
  const aria = `Scatter chart of ${dishes.length} dishes by orders and margin. Stars: ${stars.join(', ') || 'none'}.`;
  const peek = dishes.find((d) => d.id === peekId) ?? thinnest;
  const pkx = PX(peek.sold);
  const pkRight = pkx > 230;
  const ariaFor = (d: Dish, what: string) =>
    `${d.name}, ${d.sold} orders, ${d.margin}% margin, ${d.status}. ${what}`;

  return (
    <div className="jt-mn-chart">
      <div className="jt-mn-chart__head">
        <h2 className="jt-mn-h2">Popularity vs margin</h2>
        <span className="jt-mn-sub">
          Lines show the menu average · {Math.round(avgSold)} orders ·{' '}
          {avgMargin.toFixed(1)}% margin
        </span>
      </div>
      <svg
        className="jt-only-desk jt-mn-svg"
        viewBox="0 0 600 320"
        role="group"
        aria-label={aria}
      >
        <rect
          x={qx}
          y="20"
          width={Math.max(0, 580 - qx)}
          height={Math.max(0, qy - 20)}
          rx="14"
          fill="rgba(17,17,20,.035)"
        />
        <g stroke="rgba(17,17,20,.08)" strokeWidth="1">
          <line x1="48" y1="280" x2="580" y2="280" />
          <line x1="48" y1="20" x2="48" y2="280" />
        </g>
        <line
          x1={qx}
          y1="20"
          x2={qx}
          y2="280"
          stroke="#76716A"
          strokeWidth="1.5"
          strokeDasharray="5 5"
        />
        <line
          x1="48"
          y1={qy}
          x2="580"
          y2={qy}
          stroke="#76716A"
          strokeWidth="1.5"
          strokeDasharray="5 5"
        />
        <g
          fontFamily="Inter, sans-serif"
          fontSize="11"
          fontWeight="700"
          fill="#55565C"
          letterSpacing=".08em"
        >
          <text x="570" y="38" textAnchor="end">
            STARS
          </text>
          <text x="570" y="270" textAnchor="end">
            POPULAR · LOWER MARGIN
          </text>
          <text x="60" y="38">
            OPPORTUNITY · SELLS SLOWLY
          </text>
        </g>
        <g fontFamily="JetBrains Mono, monospace" fontSize="10" fill="#55565C">
          <text x="40" y="24" textAnchor="end">
            {hi}%
          </text>
          <text x="40" y="153" textAnchor="end">
            {mid}%
          </text>
          <text x="40" y="283" textAnchor="end">
            {lo}%
          </text>
          <text x="48" y="300">
            0
          </text>
          <text x={qx} y="300" textAnchor="middle">
            {Math.round(avgSold)}
          </text>
          <text x="580" y="300" textAnchor="end">
            {max}
          </text>
        </g>
        <text
          x="314"
          y="318"
          textAnchor="middle"
          fontFamily="Inter, sans-serif"
          fontSize="11"
          fill="#55565C"
        >
          Orders
        </text>
        {dishes.map((d, k) => {
          const x = X(d.sold);
          const y = Y(d.margin);
          const right = x > 490;
          return (
            <g
              key={d.id}
              role="button"
              tabIndex={0}
              aria-label={ariaFor(d, 'Open details')}
              className="jt-mn-dot"
              style={{ animationDelay: `${(0.8 + k * 0.05).toFixed(2)}s` }}
              onClick={() => onOpen(d.id)}
              onKeyDown={onKey(() => onOpen(d.id))}
            >
              <circle cx={x} cy={y} r="16" fill="transparent" />
              <circle
                cx={x}
                cy={y}
                r={selectedId === d.id ? 9 : 7}
                fill={STATUS[d.status].fill}
                stroke="#111114"
                strokeWidth="1.5"
              />
              <text
                x={right ? x - 12 : x + 12}
                y={y + 4}
                textAnchor={right ? 'end' : 'start'}
                fontFamily="Inter, sans-serif"
                fontSize="11.5"
                fontWeight="600"
                fill="#111114"
              >
                {d.name}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="jt-only-phone jt-mn-peek-wrap">
        <svg
          className="jt-mn-svg"
          viewBox="0 0 340 272"
          role="group"
          aria-label={aria}
        >
          <rect
            x={pqx}
            y="20"
            width={Math.max(0, 328 - pqx)}
            height={Math.max(0, pqy - 20)}
            rx="12"
            fill="rgba(17,17,20,.035)"
          />
          <g stroke="rgba(17,17,20,.08)" strokeWidth="1">
            <line x1="34" y1="228" x2="328" y2="228" />
            <line x1="34" y1="20" x2="34" y2="228" />
          </g>
          <line
            x1={pqx}
            y1="20"
            x2={pqx}
            y2="228"
            stroke="#76716A"
            strokeWidth="1.5"
            strokeDasharray="4 4"
          />
          <line
            x1="34"
            y1={pqy}
            x2="328"
            y2={pqy}
            stroke="#76716A"
            strokeWidth="1.5"
            strokeDasharray="4 4"
          />
          <g
            fontFamily="Inter, sans-serif"
            fontSize="10.5"
            fontWeight="700"
            fill="#55565C"
            letterSpacing=".06em"
          >
            <text x="324" y="34" textAnchor="end">
              STARS
            </text>
            <text x="324" y="220" textAnchor="end">
              POPULAR · LOWER MARGIN
            </text>
            <text x="42" y="34">
              OPPORTUNITY
            </text>
          </g>
          <g
            fontFamily="JetBrains Mono, monospace"
            fontSize="10.5"
            fill="#55565C"
          >
            <text x="28" y="24" textAnchor="end">
              {hi}%
            </text>
            <text x="28" y="128" textAnchor="end">
              {mid}%
            </text>
            <text x="28" y="231" textAnchor="end">
              {lo}%
            </text>
            <text x="34" y="246">
              0
            </text>
            <text x={pqx} y="246" textAnchor="middle">
              {Math.round(avgSold)}
            </text>
            <text x="328" y="246" textAnchor="end">
              {max}
            </text>
          </g>
          <text
            x="181"
            y="266"
            textAnchor="middle"
            fontFamily="Inter, sans-serif"
            fontSize="11"
            fill="#55565C"
          >
            Orders →
          </text>
          {dishes.map((d) => {
            const on = d.id === peek.id;
            return (
              <g
                key={d.id}
                role="button"
                tabIndex={0}
                aria-label={ariaFor(d, 'Show below the chart')}
                aria-pressed={on}
                className="jt-mn-pdot"
                onClick={() => setPeekId(d.id)}
                onKeyDown={onKey(() => setPeekId(d.id))}
              >
                <circle
                  cx={PX(d.sold)}
                  cy={PY(d.margin)}
                  r="22"
                  fill="transparent"
                />
                <circle
                  cx={PX(d.sold)}
                  cy={PY(d.margin)}
                  r={on ? 9 : 7}
                  fill={STATUS[d.status].fill}
                  stroke="#111114"
                  strokeWidth={on ? 2.5 : 1.5}
                />
              </g>
            );
          })}
          <text
            x={pkRight ? pkx - 14 : pkx + 14}
            y={PY(peek.margin) + 4}
            textAnchor={pkRight ? 'end' : 'start'}
            fontFamily="Inter, sans-serif"
            fontSize="12"
            fontWeight="700"
            fill="#111114"
            stroke="#FFFFFF"
            strokeWidth="4"
            strokeLinejoin="round"
            paintOrder="stroke"
            pointerEvents="none"
          >
            {peek.name}
          </text>
        </svg>
        <div role="status" className="jt-mn-peek">
          <span
            className="jt-mn-swatch"
            style={{ background: STATUS[peek.status].fill }}
          />
          <span className="jt-mn-peek__text">
            <span className="jt-mn-peek__name">
              {peek.name}{' '}
              <span className="jt-mn-peek__status">· {peek.status}</span>
            </span>
            <span className="jt-mn-peek__line">
              {pct(peek.margin)} margin · {peek.sold} orders
            </span>
          </span>
          <button
            type="button"
            className="jt-pk-btn jt-pk-btn--small-glass"
            onClick={() => onOpen(peek.id)}
          >
            Details
          </button>
        </div>
        <span className="jt-mn-hint">Tap a dot to see which dish it is.</span>
      </div>
    </div>
  );
}
