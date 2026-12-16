import { currentState } from "../api/demo/recorded";
import { isRecorded } from "./space";

/** French formatting. Every moment is displayed in UTC, like the engine stores it. */
const options = { timeZone: "UTC" } as const;
const time = new Intl.DateTimeFormat("fr-FR", { ...options, hour: "2-digit", minute: "2-digit" });
const clock = new Intl.DateTimeFormat("fr-FR", { ...options, timeStyle: "medium" });
const shortDay = new Intl.DateTimeFormat("fr-FR", { ...options, day: "numeric", month: "short" });
const fullDay = new Intl.DateTimeFormat("fr-FR", {
  ...options,
  day: "numeric",
  month: "short",
  year: "numeric",
});
const integers = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const decimals = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });

type Moment = string | Date;
const at = (moment: Moment) => (typeof moment === "string" ? new Date(moment) : moment);

export const formatTime = (moment: Moment) => time.format(at(moment));
export const formatClock = (moment: Moment) => clock.format(at(moment));
export const formatDay = (moment: Moment) => fullDay.format(at(moment));
export const formatShortDay = (moment: Moment) => shortDay.format(at(moment));

/** Day of reference: a recorded situation does not age. */
const today = (): Moment => (isRecorded ? currentState().now : new Date());

/** « 14:05 » today, « 12 déc. 14:05 » otherwise. */
export function formatMoment(moment: Moment, now: Moment = today()): string {
  return formatDay(moment) === formatDay(now)
    ? formatTime(moment)
    : `${formatShortDay(moment)} ${formatTime(moment)}`;
}

export const formatFull = (moment: Moment) => `${formatDay(moment)} à ${formatClock(moment)} UTC`;

export const formatCount = (value: number) => integers.format(value);
export const formatNumber = (value: number) => decimals.format(value);
export const formatMs = (value: number) => `${integers.format(value)} ms`;

/** 95,45 % but 100 %: a rate below 100 is never rounded up to 100. */
export function formatRatio(value: number): string {
  const percent = value * 100;
  const rounded = percent < 100 ? Math.min(percent, 99.99) : percent;
  return `${decimals.format(rounded)} %`;
}

export const formatSigned = (value: number, unit = "") =>
  `${value > 0 ? "+" : value < 0 ? "−" : ""}${decimals.format(Math.abs(value))}${unit}`;

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} o`;
  if (bytes < 1024 ** 2) return `${decimals.format(Math.round(bytes / 102.4) / 10)} Ko`;
  return `${decimals.format(Math.round(bytes / 1024 / 102.4) / 10)} Mo`;
}

export function formatDuration(seconds: number): string {
  const value = Math.abs(seconds);
  if (value < 60) return `${Math.round(value)} s`;
  const minutes = Math.floor(value / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48)
    return minutes % 60 ? `${hours} h ${String(minutes % 60).padStart(2, "0")}` : `${hours} h`;
  const days = Math.floor(hours / 24);
  return hours % 24 ? `${days} j ${hours % 24} h` : `${days} j`;
}

/** Exact value for a field: « 90s », « 5min », « 1h ». The server reads the same notation. */
export function durationInput(seconds: number): string {
  for (const [unit, size] of [
    ["j", 86_400],
    ["h", 3600],
    ["min", 60],
  ] as const) {
    if (seconds >= size && seconds % size === 0) return `${seconds / size}${unit}`;
  }
  return `${seconds}s`;
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${formatCount(count)} ${count > 1 ? many : one}`;
}
