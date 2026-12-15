/**
 * « Horizon de surveillance » : one beacon per real source, as seen from the crow's nest.
 *
 * The position only follows the alphabetical order, so that a source always stays at the same
 * place. It is neither a location nor a distance. States come from the engine, and a beacon only
 * moves while a verification is really running.
 */
import { useState } from "react";
import { Link } from "react-router";

import { formatDuration, plural } from "../app/format";
import { labels, SOURCE_MARKS } from "../app/labels";
import symbol from "../assets/brand/logo-symbol.svg";
import { useNow } from "../hooks/useNow";
import { useWidth } from "../hooks/useWidth";
import type { SourceView } from "../types/api";
import { Legend, Tooltip } from "./ChartFrame";

const PER_ARC = 14;
const MAX_ARCS = 4;
/** Beyond this number of sources, names are only given on hover, focus and in the list. */
const MAX_NAMES = 14;
const STATUSES = ["available", "degraded", "unavailable", "not_evaluated"] as const;

interface Beacon {
  source: SourceView;
  x: number;
  y: number;
}

/** Spread the sources over arcs, from left to right, then from the outside to the inside. */
export function placeBeacons(sources: SourceView[], width: number, height: number): Beacon[] {
  const ordered = [...sources].sort((a, b) => a.name.localeCompare(b.name, "fr"));
  const arcs = Math.min(MAX_ARCS, Math.ceil(ordered.length / PER_ARC));
  const size = Math.ceil(ordered.length / Math.max(1, arcs));
  return ordered.map((source, index) => {
    const arc = Math.floor(index / size);
    const count = Math.min(size, ordered.length - arc * size);
    const ratio = 1 - arc * 0.2;
    // A margin on both sides keeps the names inside the drawing.
    const angle = Math.PI * (0.94 - (0.88 * ((index % size) + 0.5)) / count);
    return {
      source,
      x: width / 2 + Math.cos(angle) * (width / 2 - 56) * ratio,
      y: height - 26 - Math.sin(angle) * (height - 84) * ratio,
    };
  });
}

function describe(source: SourceView, now: Date): string {
  const last = source.last_check;
  const parts = [source.name, labels.sourceStatuses[source.status]];
  if (source.running) parts.push("vérification en cours");
  if (last) {
    const age = (now.getTime() - new Date(last.at).getTime()) / 1000;
    parts.push(`observée il y a ${formatDuration(age)}`);
  }
  if (source.active_incidents)
    parts.push(plural(source.active_incidents, "incident actif", "incidents actifs"));
  return parts.join(", ");
}

export function Horizon({ sources }: { sources: SourceView[] }) {
  const [ref, width] = useWidth<HTMLDivElement>(680);
  const [active, setActive] = useState<Beacon | null>(null);
  const now = useNow();
  const height = Math.round(Math.min(286, Math.max(220, width * 0.42)));
  const enabled = sources.filter((source) => source.enabled);
  const capacity = PER_ARC * MAX_ARCS;
  const beacons = placeBeacons(enabled.slice(0, capacity), width, height);
  const named = beacons.length <= MAX_NAMES && width / Math.max(1, beacons.length) > 60;
  const base = height - 26;
  const crop = (name: string) => {
    const most = Math.max(10, Math.floor(width / Math.max(6, beacons.length) / 6.6));
    return name.length > most ? `${name.slice(0, most - 1)}…` : name;
  };

  return (
    <div className="horizon" ref={ref}>
      <svg
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        role="group"
        aria-label="Sources surveillées"
      >
        <g aria-hidden="true">
          {[1, 0.72, 0.44].map((ratio) => (
            <ellipse
              key={ratio}
              className="horizon-arc"
              cx={width / 2}
              cy={base}
              rx={(width / 2 - 56) * ratio}
              ry={(height - 84) * ratio}
            />
          ))}
          <line className="horizon-sea" x1="0" x2={width} y1={base} y2={base} />
          <rect className="horizon-ground" x="0" y={base + 1} width={width} height="25" />
        </g>
        {beacons.map((beacon) => {
          const { source, x, y } = beacon;
          const mark = SOURCE_MARKS[source.status];
          return (
            <Link
              key={source.id}
              to={`/sources/${source.id}`}
              className={`beacon beacon-${mark.tone}${source.running ? " beacon-running" : ""}`}
              aria-label={describe(source, now)}
              onPointerEnter={() => setActive(beacon)}
              onPointerLeave={() => setActive(null)}
              onFocus={() => setActive(beacon)}
              onBlur={() => setActive(null)}
            >
              <line
                className={
                  source.last_check && !source.stale ? "beacon-line" : "beacon-line beacon-line-old"
                }
                x1={width / 2}
                y1={base - 30}
                x2={x}
                y2={y}
              />
              {source.running && <circle className="beacon-halo" cx={x} cy={y} r="22" />}
              <circle className="beacon-hit" cx={x} cy={y} r="22" />
              <circle className="beacon-ring" cx={x} cy={y} r="13" />
              <text className="beacon-sign" x={x} y={y} dy="0.35em" textAnchor="middle">
                {mark.sign}
              </text>
              {named && crop(source.name) === source.name && (
                <text className="beacon-name" x={x} y={y - 22} textAnchor="middle">
                  {source.name}
                </text>
              )}
            </Link>
          );
        })}
        {/* A shortened name is only a drawing: the link keeps the complete one. */}
        {named && (
          <g aria-hidden="true" pointerEvents="none">
            {beacons
              .filter(({ source }) => crop(source.name) !== source.name)
              .map(({ source, x, y }) => (
                <text key={source.id} className="beacon-name" x={x} y={y - 22} textAnchor="middle">
                  {crop(source.name)}
                </text>
              ))}
          </g>
        )}
        <image
          href={symbol}
          x={width / 2 - 23}
          y={base - 46}
          width="46"
          height="46"
          aria-hidden="true"
        />
      </svg>
      {active && (
        <Tooltip x={active.x} width={width}>
          <strong>{active.source.name}</strong>
          {describe(active.source, now)
            .split(", ")
            .slice(1)
            .map((line) => (
              <span key={line}>{line}</span>
            ))}
        </Tooltip>
      )}
      <Legend>
        {STATUSES.map((status) => (
          <li key={status}>
            <span className={`text-${SOURCE_MARKS[status].tone}`} aria-hidden="true">
              {SOURCE_MARKS[status].sign}
            </span>
            {labels.sourceStatuses[status]}{" "}
            <span className="data">
              {enabled.filter((source) => source.status === status).length}
            </span>
          </li>
        ))}
      </Legend>
      <p className="muted small">
        Ordre alphabétique : la position n'indique ni un lieu ni une distance. Trait pointillé :
        aucune observation récente.
        {enabled.length > capacity &&
          ` Les ${capacity} sources les plus urgentes sont affichées, sur ${enabled.length}.`}
      </p>
    </div>
  );
}
