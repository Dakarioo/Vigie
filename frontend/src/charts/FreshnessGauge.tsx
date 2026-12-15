import { formatDuration } from "../app/format";
import type { Tone } from "../app/labels";

interface GaugeProps {
  age: number;
  warning: number | null | undefined;
  critical: number | null | undefined;
  tone: Tone;
}

/** Age of the data on a rule that always goes beyond the thresholds. */
export function FreshnessGauge({ age, warning, critical, tone }: GaugeProps) {
  const limits = [
    { value: warning, label: "Avertissement", tone: "warning" },
    { value: critical, label: "Critique", tone: "error" },
  ].filter((item): item is { value: number; label: string; tone: string } => !!item.value);
  const scale = Math.max(age, ...limits.map((item) => item.value)) * 1.25 || 1;
  const at = (value: number) => `${(value / scale) * 100}%`;
  return (
    <div className="gauge">
      <div className="gauge-track" aria-hidden="true">
        <span className={`gauge-fill fill-${tone}`} style={{ width: at(age) }} />
        {limits.map((item) => (
          <span
            key={item.label}
            className={`gauge-tick fill-${item.tone}`}
            style={{ left: at(item.value) }}
          />
        ))}
      </div>
      {limits.length > 0 ? (
        <ul className="legend">
          {limits.map((item) => (
            <li key={item.label}>
              <span className={`gauge-key fill-${item.tone}`} aria-hidden="true" />
              {item.label} <span className="data">{formatDuration(item.value)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">Aucun seuil configuré : l'âge est affiché et n'alerte pas.</p>
      )}
    </div>
  );
}
