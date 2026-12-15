import { formatDuration, formatMoment, formatRatio, plural } from "../app/format";
import { cx } from "../components/ui";
import type { CompactTimeline, SlotState } from "../types/api";
import { Legend, Tooltip } from "./ChartFrame";
import { useCursor } from "./cursor";
import { useWidth } from "../hooks/useWidth";

const STATES: Record<SlotState, string> = {
  available: "Disponible",
  available_invalid: "Contenu invalide",
  unavailable: "Échec",
  unobserved: "Non observé",
  idle: "Aucune vérification prévue",
};

export function SlotLegend({ invalid = false }: { invalid?: boolean }) {
  const states: SlotState[] = invalid
    ? ["available", "available_invalid", "unavailable", "unobserved"]
    : ["available", "unavailable", "unobserved"];
  return (
    <Legend>
      {states.map((state) => (
        <li key={state}>
          <span className={`slot slot-${state}`} aria-hidden="true" />
          {STATES[state]}
        </li>
      ))}
    </Legend>
  );
}

const slotStart = (timeline: CompactTimeline, index: number) =>
  new Date(new Date(timeline.start).getTime() + index * timeline.slot_seconds * 1000);

export function describeTimeline(timeline: CompactTimeline): string {
  const counted = (state: SlotState) => timeline.states.filter((item) => item === state).length;
  return [
    `${timeline.states.length} créneaux de ${formatDuration(timeline.slot_seconds)}`,
    timeline.availability === null
      ? "disponibilité inconnue"
      : `disponibilité ${formatRatio(timeline.availability)}`,
    plural(counted("unavailable"), "créneau en échec", "créneaux en échec"),
    plural(counted("unobserved"), "créneau non observé", "créneaux non observés"),
  ].join(", ");
}

interface StripProps {
  timeline: CompactTimeline;
  name: string;
  tall?: boolean;
}

/** One cell per slot. A cell holding several verifications shows the worst of them. */
export function AvailabilityStrip({ timeline, name, tall }: StripProps) {
  const count = timeline.states.length;
  const { index, setIndex, keyboard } = useCursor(count);
  const [ref, width] = useWidth<HTMLDivElement>(400);
  const state = index === null ? undefined : timeline.states[index];
  return (
    // The strip is read with the arrows: it has to receive the focus.

    <div
      ref={ref}
      className={cx("strip", tall && "strip-tall")}
      role="group"
      aria-roledescription="frise de disponibilité"
      aria-label={`${name} : ${describeTimeline(timeline)}`}
      {...keyboard}
      onPointerLeave={() => setIndex(null)}
    >
      {timeline.states.map((item, position) => (
        <span
          key={position}
          className={cx("slot", `slot-${item}`, position === index && "slot-active")}
          onPointerEnter={() => setIndex(position)}
        />
      ))}
      {index !== null && state && (
        <Tooltip x={((index + 0.5) / count) * width} width={width}>
          <strong>{STATES[state]}</strong>
          <span className="data">
            {formatMoment(slotStart(timeline, index))} à{" "}
            {formatMoment(slotStart(timeline, index + 1))} UTC
          </span>
          {(timeline.checks[index] ?? 0) > 0 && (
            <span>
              {plural(timeline.checks[index] ?? 0, "vérification")}
              {(timeline.failures[index] ?? 0) > 0 &&
                `, ${plural(timeline.failures[index] ?? 0, "échec")}`}
            </span>
          )}
        </Tooltip>
      )}
    </div>
  );
}

/** Hours under the strips. */
export function StripAxis({ timeline, ticks = 4 }: { timeline: CompactTimeline; ticks?: number }) {
  const last = timeline.states.length;
  return (
    <div className="strip-axis data" aria-hidden="true">
      {Array.from({ length: ticks }, (_, index) => (
        <span key={index}>
          {formatMoment(slotStart(timeline, Math.round((last * index) / (ticks - 1))))}
        </span>
      ))}
    </div>
  );
}
