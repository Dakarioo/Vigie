/** Measures over time: a broken line or bars, with their thresholds and unobserved periods. */
import { useId, useMemo, type PointerEvent, type ReactNode } from "react";

import { formatMoment, plural } from "../app/format";
import { useWidth } from "../hooks/useWidth";
import type { SeriesPoint, UnobservedPeriod } from "../types/api";
import { Tooltip, ValuesTable } from "./ChartFrame";
import { useCursor } from "./cursor";
import { nearest, niceTicks, segments, timeTicks } from "./scale";

export interface Threshold {
  value: number;
  label: string;
  tone: "warning" | "error" | "info";
}

interface SeriesChartProps {
  kind: "line" | "bars";
  name: string;
  points: SeriesPoint[];
  unobserved: UnobservedPeriod[];
  start: string;
  end: string;
  value: (point: SeriesPoint) => number | null | undefined;
  /** Extent of the measures grouped in one point, when there are several of them. */
  range?: (point: SeriesPoint) => [number, number] | null;
  format: (value: number) => string;
  /** Value without its unit, for the axis. */
  axis?: (value: number) => string;
  valueLabel: string;
  thresholds?: Threshold[];
  /** Names the highest point: never all of them. */
  peak?: boolean;
  height?: number;
  pointNote?: (point: SeriesPoint) => ReactNode;
}

const TOP = 26;
const BOTTOM = 26;
const MAX_BAR = 16;
const RIGHT = 12;
/** Beyond this number, points would hide the line. */
const MAX_DOTS = 80;

export function SeriesChart(props: SeriesChartProps) {
  const { kind, name, value, format, thresholds = [], height = 196 } = props;
  const axis = props.axis ?? format;
  const hatch = useId();
  const [ref, width] = useWidth<HTMLDivElement>();

  const start = new Date(props.start).getTime();
  const end = new Date(props.end).getTime();
  const points = useMemo(
    () =>
      props.points.map((point) => ({
        source: point,
        at: new Date(point.at).getTime(),
        value: value(point) ?? null,
      })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [props.points],
  );
  const holes = props.unobserved.map((hole) => ({
    start: Math.max(start, new Date(hole.start).getTime()),
    end: Math.min(end, new Date(hole.end).getTime()),
  }));
  const { index, setIndex, keyboard } = useCursor(points.length);

  const measured = points.filter((point) => point.value !== null) as {
    source: SeriesPoint;
    at: number;
    value: number;
  }[];
  const highest = Math.max(
    0,
    ...measured.map((point) => props.range?.(point.source)?.[1] ?? point.value),
  );
  // A threshold far above the measures would flatten them: it is then only written.
  const shown = thresholds.filter((item) => item.value <= Math.max(highest, 1e-9) * 3);
  const ticks = niceTicks(Math.max(highest * 1.02, ...shown.map((item) => item.value * 1.05)));
  const maximum = ticks[ticks.length - 1] ?? 1;

  const left = Math.max(34, ...ticks.map((tick) => axis(tick).length * 7.4 + 12));
  const inner = Math.max(40, width - left - RIGHT);
  // Bars are centred on their moment: the first and the last one need half of their width.
  const inset = kind === "bars" ? MAX_BAR / 2 : 0;
  const x = (at: number) =>
    left + inset + ((at - start) / Math.max(1, end - start)) * (inner - 2 * inset);
  const y = (amount: number) => TOP + (1 - amount / maximum) * (height - TOP - BOTTOM);
  const floor = height - BOTTOM;

  const spacing = points
    .slice(1)
    .map((point, position) => x(point.at) - x(points[position]?.at ?? 0));
  const typical = spacing.length ? [...spacing].sort((a, b) => a - b)[spacing.length >> 1] : 24;
  const bar = Math.max(1, Math.min(MAX_BAR, (typical ?? MAX_BAR) - 2));
  // The hole starts at the last known measure: its bar must not be covered.
  const margin = kind === "bars" ? bar / 2 + 2 : 0;
  const dots = points.length <= MAX_DOTS;
  const peak =
    props.peak && kind === "line"
      ? measured.reduce<(typeof measured)[number] | null>(
          (best, point) => (!best || point.value > best.value ? point : best),
          null,
        )
      : null;

  const moments = points.map((point) => point.at);
  const onPointerMove = (event: PointerEvent<SVGSVGElement>) => {
    if (!moments.length) return;
    const box = event.currentTarget.getBoundingClientRect();
    const at =
      start +
      (((event.clientX - box.left) * (width / box.width) - left - inset) / (inner - 2 * inset)) *
        (end - start);
    setIndex(nearest(moments, at));
  };
  const active = index === null ? null : points[index];

  const tone = (item: { value: number }) =>
    thresholds.reduce<string>(
      (current, limit) => (item.value > limit.value ? limit.tone : current),
      "",
    );

  return (
    <div className="chart" ref={ref}>
      {/* Read with the arrows: the chart has to receive the focus. */}
      <div
        role="group"
        aria-roledescription="graphique"
        aria-label={`${name}, ${plural(measured.length, "mesure")}${
          measured.length ? `, maximum ${format(highest)}` : ""
        }. Flèches pour lire les valeurs.`}
        className="chart-area"
        {...keyboard}
      >
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          aria-hidden="true"
          onPointerMove={onPointerMove}
          onPointerLeave={() => setIndex(null)}
        >
          <defs>
            <pattern
              id={hatch}
              width="6"
              height="6"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <line className="chart-hatch" x1="0" y1="0" x2="0" y2="6" />
            </pattern>
          </defs>
          {ticks.map((tick) => (
            <g key={tick}>
              <line className="chart-grid" x1={left} x2={width - RIGHT} y1={y(tick)} y2={y(tick)} />
              <text className="chart-text" x={left - 10} y={y(tick)} dy="0.34em" textAnchor="end">
                {axis(tick)}
              </text>
            </g>
          ))}
          {timeTicks(start, end, width > 520 ? 5 : 3).map((tick, position, all) => (
            <text
              key={tick.at}
              className="chart-text"
              x={x(tick.at)}
              y={height - 6}
              textAnchor={position === 0 ? "start" : position === all.length - 1 ? "end" : "middle"}
            >
              {tick.label}
            </text>
          ))}
          {holes.map((hole) => (
            <rect
              key={hole.start}
              className="chart-hole"
              x={x(hole.start) + margin}
              y={TOP}
              width={Math.max(2, x(hole.end) - x(hole.start) - 2 * margin)}
              height={floor - TOP}
              fill={`url(#${hatch})`}
            />
          ))}
          {shown.map((item) => (
            <line
              key={item.label}
              className={`chart-threshold chart-${item.tone}`}
              x1={left}
              x2={width - RIGHT}
              y1={y(item.value)}
              y2={y(item.value)}
            />
          ))}
          {active && (
            <line
              className="chart-cursor"
              x1={x(active.at)}
              x2={x(active.at)}
              y1={TOP}
              y2={floor}
            />
          )}
          {props.range &&
            points.map((point) => {
              const extent = props.range?.(point.source);
              return extent ? (
                <line
                  key={point.at}
                  className="chart-range"
                  x1={x(point.at)}
                  x2={x(point.at)}
                  y1={y(extent[0])}
                  y2={y(extent[1])}
                />
              ) : null;
            })}
          {kind === "line"
            ? segments(points, holes).map((group) => (
                <polyline
                  key={group[0]?.at}
                  className="chart-line"
                  points={group.map((point) => `${x(point.at)},${y(point.value)}`).join(" ")}
                />
              ))
            : measured.map((point) =>
                point.value === 0 ? (
                  <text
                    key={point.at}
                    className="chart-text"
                    x={x(point.at)}
                    y={floor - 5}
                    textAnchor="middle"
                  >
                    0
                  </text>
                ) : (
                  <rect
                    key={point.at}
                    className={
                      index !== null && points[index]?.at === point.at
                        ? "chart-bar chart-bar-active"
                        : "chart-bar"
                    }
                    x={x(point.at) - bar / 2}
                    y={y(point.value)}
                    width={bar}
                    height={floor - y(point.value)}
                    rx={Math.min(2, bar / 4)}
                  />
                ),
              )}
          {kind === "line" &&
            segments(points, holes)
              .flatMap((group) => (dots ? group : group.length === 1 ? group : []))
              .map((point) => (
                <circle
                  key={point.at}
                  className={`chart-dot chart-${tone(point)}`}
                  cx={x(point.at)}
                  cy={y(point.value)}
                  r={3}
                />
              ))}
          {points
            .filter((point) => point.source.failures > 0)
            .map((point) => (
              <path
                key={point.at}
                className="chart-failure"
                d={`M${x(point.at) - 3.5} ${floor - 12}l7 7m0 -7l-7 7`}
              />
            ))}
          {peak && peak.value > 0 && measured.length > 2 && (
            <g className={`chart-peak chart-${tone(peak)}`}>
              <circle cx={x(peak.at)} cy={y(peak.value)} r={4.5} />
              <text
                x={Math.min(Math.max(x(peak.at), left + 60), width - 72)}
                y={Math.max(12, y(peak.value) - 11)}
                textAnchor="middle"
              >
                {`${formatMoment(new Date(peak.at))} · ${format(peak.value)}`}
              </text>
            </g>
          )}
          {active?.value != null && kind === "line" && (
            <circle
              className="chart-dot chart-dot-active"
              cx={x(active.at)}
              cy={y(active.value)}
              r={5}
            />
          )}
        </svg>
        {active && (
          <Tooltip x={x(active.at)} width={width}>
            <strong>{active.value === null ? "Aucune mesure" : format(active.value)}</strong>
            <span className="data">{formatMoment(new Date(active.at))} UTC</span>
            {active.source.checks > 1 && (
              <span>Médiane de {plural(active.source.checks, "vérification")}</span>
            )}
            {active.source.failures > 0 && (
              <span className="text-error">× {plural(active.source.failures, "échec")}</span>
            )}
            {props.pointNote?.(active.source)}
          </Tooltip>
        )}
      </div>
      <ValuesTable
        caption={name}
        columns={["Date (UTC)", props.valueLabel, "Vérifications", "Échecs"]}
        rows={points.map((point) => [
          formatMoment(new Date(point.at)),
          point.value === null ? "n. d." : format(point.value),
          point.source.checks,
          point.source.failures,
        ])}
      />
    </div>
  );
}
