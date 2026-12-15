import { useCallback } from "react";
import { useSearchParams } from "react-router";

/**
 * Filters live in the address: a filtered list can be reloaded, and « back » works.
 * Changing a filter returns to the first page.
 */
export function useFilters() {
  const [params, setParams] = useSearchParams();
  const get = useCallback((name: string, fallback = "") => params.get(name) ?? fallback, [params]);
  const set = useCallback(
    (changes: Record<string, string | null>, options: { keepPage?: boolean } = {}) =>
      setParams(
        (current) => {
          const next = new URLSearchParams(current);
          if (!options.keepPage) next.delete("page");
          for (const [name, value] of Object.entries(changes)) {
            if (value) next.set(name, value);
            else next.delete(name);
          }
          return next;
        },
        { replace: true, preventScrollReset: true },
      ),
    [setParams],
  );
  const page = Math.max(1, Number.parseInt(get("page", "1"), 10) || 1);
  const setPage = useCallback(
    (value: number) => set({ page: value > 1 ? String(value) : null }, { keepPage: true }),
    [set],
  );
  return { get, set, page, setPage };
}
