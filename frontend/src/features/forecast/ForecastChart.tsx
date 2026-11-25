import {
  chartGeometry,
  n2,
  SERIES_COLOR,
  SERIES_KEYS,
  weekDay,
  type ChartBox,
  type SeriesRow,
} from './forecastModel';

/**
 * Historical predictions line chart (Forecast.dc.html desktop 640x240 / phone 340x216 SVG):
 * recorded (ink), model (amber), weekly baseline (dashed). Hover (desktop) or tap (phone)
 * a day to see its numbers; the daily table holds the exact values for keyboard users.
 */
export function ForecastChart({
  rows,
  box,
  phone,
  hover,
  onHover,
  ariaLabel,
}: {
  rows: ReadonlyArray<SeriesRow>;
  box: ChartBox;
  phone: boolean;
  hover: number | null;
  onHover: (i: number | null) => void;
  ariaLabel: string;
}) {
  const g = chartGeometry(rows, box);
  const H = phone ? 216 : 240;
  const bandTop = box.Y1 - (phone ? 0 : 4);
  const bandH = box.Y0 - bandTop;
  const labelY = phone ? 208 : 232;
  const hr = hover != null ? rows[hover] : undefined;
  const hx = hover != null ? g.xs(hover) : 0;
  const flip = hover != null && hover > rows.length * (phone ? 0.5 : 0.6);
  return (
    <div className="jt-fc-chart" onMouseLeave={() => onHover(null)}>
      <svg
        viewBox={`0 0 ${box.W} ${H}`}
        role="img"
        aria-label={ariaLabel}
        className="jt-fc-chart__svg"
      >
        <g stroke="rgba(17,17,20,.08)" strokeWidth="1">
          {g.grid.map((l) => (
            <line
              key={l.label}
              x1={phone ? 26 : 34}
              y1={l.y}
              x2={phone ? 336 : 630}
              y2={l.y}
            />
          ))}
        </g>
        <g
          fontFamily="JetBrains Mono, monospace"
          fontSize={phone ? 11 : 10}
          fill="#55565C"
        >
          {g.grid.map((l) => (
            <text key={l.label} x="0" y={l.ty}>
              {l.label}
            </text>
          ))}
        </g>
        <g
          fontFamily="Inter, sans-serif"
          fontSize={phone ? 12 : 11}
          fontWeight="600"
          fill="#55565C"
        >
          {g.xlabels.map((l) => (
            <text key={l.x} x={l.x} y={labelY} textAnchor={l.anchor}>
              {l.label}
            </text>
          ))}
        </g>
        <g fill="rgba(17,17,20,.035)">
          {g.gaps.map((gap) => (
            <rect
              key={gap.x}
              x={gap.x}
              y={bandTop}
              width={gap.w}
              height={bandH}
            />
          ))}
        </g>
        <path d={g.paths.base} className="jt-fc-line jt-fc-line--base" />
        <path d={g.paths.obs} className="jt-fc-line jt-fc-line--obs" />
        <path d={g.paths.model} className="jt-fc-line jt-fc-line--model" />
        {hr ? (
          <g style={{ pointerEvents: 'none' }}>
            <line
              x1={hx}
              y1={bandTop}
              x2={hx}
              y2={box.Y0}
              stroke="rgba(17,17,20,.35)"
              strokeWidth="1"
            />
            {SERIES_KEYS.map((k) =>
              hr[k] == null ? null : (
                <circle
                  key={k}
                  cx={hx}
                  cy={g.ys(hr[k] as number)}
                  r="4.5"
                  fill={SERIES_COLOR[k]}
                  stroke="#FFFFFF"
                  strokeWidth="2"
                />
              ),
            )}
          </g>
        ) : null}
        <g fill="transparent">
          {g.cols.map((c, i) => (
            <rect
              key={c.x}
              x={c.x}
              y="0"
              width={c.w}
              height={phone ? 190 : 214}
              onMouseEnter={() => onHover(i)}
              onClick={() => onHover(i)}
            />
          ))}
        </g>
      </svg>
      {hr ? (
        <div
          role="status"
          className="jt-fc-tip"
          style={{
            top: phone ? 0 : 4,
            left: `${((hx / box.W) * 100).toFixed(2)}%`,
            transform: `translateX(${flip ? `calc(-100% - ${phone ? 10 : 12}px)` : `${phone ? 10 : 12}px`})`,
          }}
        >
          <span className="jt-fc-tip__date">{weekDay(hr.date)}</span>
          <span className="jt-fc-tip__mono">
            Recorded{' '}
            {hr.quantity_observed == null
              ? 'unknown'
              : String(hr.quantity_observed)}
          </span>
          <span className="jt-fc-tip__mono jt-fc-tip__model">
            Model {n2(hr.model_prediction)}
          </span>
          <span className="jt-fc-tip__mono jt-fc-tip__base">
            Baseline {n2(hr.baseline_prediction)}
          </span>
        </div>
      ) : null}
    </div>
  );
}
