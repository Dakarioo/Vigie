/** Geometry of the charts. No measure is computed here: values come from the engine. */
import { formatShortDay, formatTime } from "../app/format";

const STEPS = [1, 2, 2.5, 5, 10];

/** Three to five round graduations, from zero to at least `maximum`. */
export function niceTicks(maximum: number, count = 3): number[] {
  if (!(maximum > 0)) return [0, 1];
  const raw = maximum / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = (STEPS.find((item) => item * power >= raw) ?? 10) * power;
  const ticks = [];
  for (let index = 0; index * step < maximum + step; index += 1) {
    ticks.push(Number((index * step).toPrecision(12)));
  }
  return ticks;
}

/** Regular moments, written as hours within two days and as dates beyond. */
export function timeTicks(start: number, end: number, count: number) {
  const byDay = end - start > 2 * 86_400_000;
  return Array.from({ length: count }, (_, index) => {
    const at = start + ((end - start) * index) / (count - 1);
    return { at, label: byDay ? formatShortDay(new Date(at)) : formatTime(new Date(at)) };
  });
}

/** Index of the closest value of a sorted list. */
export function nearest(sorted: number[], target: number): number {
  let low = 0;
  let high = sorted.length - 1;
  while (low < high) {
    const middle = (low + high) >> 1;
    if ((sorted[middle] ?? 0) < target) low = middle + 1;
    else high = middle;
  }
  const before = sorted[low - 1];
  const here = sorted[low];
  return before !== undefined && here !== undefined && target - before < here - target
    ? low - 1
    : low;
}

/**
 * Consecutive points that may be joined. A missing value or an unobserved period breaks the
 * line: nothing is ever interpolated.
 */
export function segments<T extends { at: number; value: number | null }>(
  points: T[],
  holes: { start: number; end: number }[],
): (T & { value: number })[][] {
  const groups: (T & { value: number })[][] = [];
  let current: (T & { value: number })[] = [];
  let previous: number | null = null;
  for (const point of points) {
    const from = previous ?? Infinity;
    const crossed = holes.some((hole) => hole.start >= from - 1 && hole.start < point.at);
    if (crossed || point.value === null) {
      if (current.length) groups.push(current);
      current = [];
    }
    if (point.value !== null) current.push({ ...point, value: point.value });
    previous = point.at;
  }
  if (current.length) groups.push(current);
  return groups;
}
