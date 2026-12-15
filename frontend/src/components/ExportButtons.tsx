import { useMutation } from "@tanstack/react-query";

import { download } from "../api/client";
import { useToast } from "./Toast";
import { Button } from "./ui";

/** Files prepared by the engine, for the selection currently displayed. */
export function ExportButtons({
  path,
  params,
  label,
}: {
  path: string;
  params: Record<string, unknown>;
  label: string;
}) {
  const toast = useToast();
  const run = useMutation({
    mutationFn: (format: "csv" | "json") => download(path, { ...params, format }),
    onSuccess: (name) => toast(`${name} a été téléchargé.`),
    onError: (error) => toast(error.message, "error"),
  });
  return (
    <span className="export" role="group" aria-label={label}>
      <Button busy={run.isPending} onClick={() => run.mutate("csv")}>
        Exporter en CSV
      </Button>
      <Button busy={run.isPending} onClick={() => run.mutate("json")}>
        JSON
      </Button>
    </span>
  );
}
