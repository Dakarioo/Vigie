import { useCallback, useState, type KeyboardEvent } from "react";

/**
 * Reading position of a chart, moved by the pointer or by the keyboard. A chart is a single stop
 * of the Tab key; arrows, Home and End move inside it, Escape leaves the reading.
 */
export function useCursor(count: number) {
  const [index, setIndex] = useState<number | null>(null);
  const onKeyDown = useCallback(
    (event: KeyboardEvent) => {
      const moves: Record<string, (current: number) => number> = {
        ArrowRight: (current) => Math.min(count - 1, current + 1),
        ArrowLeft: (current) => Math.max(0, current - 1),
        Home: () => 0,
        End: () => count - 1,
      };
      if (event.key === "Escape") setIndex(null);
      const move = moves[event.key];
      if (!move || count === 0) return;
      event.preventDefault();
      setIndex((current) =>
        current === null ? (event.key === "Home" ? 0 : count - 1) : move(current),
      );
    },
    [count],
  );
  return {
    index: index !== null && index < count ? index : null,
    setIndex,
    keyboard: { tabIndex: 0, onKeyDown, onBlur: () => setIndex(null) },
  };
}
