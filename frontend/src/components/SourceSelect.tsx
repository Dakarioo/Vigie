import { useQuery } from "@tanstack/react-query";

import { queries } from "../api/queries";
import { Select } from "./ui";

/** Options of a filter: everything first, then each label of the engine. */
export const allOr = (first: string, values: Record<string, string>) => [
  { value: "", label: first },
  ...Object.entries(values).map(([value, label]) => ({ value, label })),
];

/** Sources by name. The complete list is short: the engine is made for a few dozens of them. */
export function useSourceNames() {
  const { data } = useQuery(queries.sources({ page_size: 200, sort: "name" }));
  return {
    loaded: data !== undefined,
    items: data?.items ?? [],
    name: (id: string) => data?.items.find((item) => item.id === id)?.name ?? id,
  };
}

export function SourceSelect({
  value,
  onChange,
  all,
}: {
  value: string;
  onChange: (value: string) => void;
  all?: string;
}) {
  const { items } = useSourceNames();
  return (
    <Select
      label="Source"
      value={value}
      options={[
        ...(all ? [{ value: "", label: all }] : []),
        ...items.map((item) => ({ value: item.id, label: item.name })),
      ]}
      onChange={onChange}
    />
  );
}
