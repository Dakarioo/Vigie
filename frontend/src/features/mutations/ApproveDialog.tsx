import { useState } from "react";

import { actions, useAction } from "../../api/queries";
import { formatFull, plural } from "../../app/format";
import { labels } from "../../app/labels";
import { ConfirmDialog } from "../../components/Dialog";
import { ErrorNotice } from "../../components/states";
import { useToast } from "../../components/Toast";
import { Badge, Code } from "../../components/ui";
import type { StructureComparison } from "../../types/api";
import { Control } from "../config/FieldEditor";
import { bySeverity, changeMark } from "./Comparator";

/** The only way to change a reference: the person sees what it replaces and what follows. */
export function ApproveDialog({
  source,
  comparison,
  onClose,
}: {
  source: { id: string; name: string };
  comparison: StructureComparison;
  onClose: () => void;
}) {
  const [note, setNote] = useState("");
  const toast = useToast();
  const { before, after, mutations } = comparison;
  const approve = useAction(actions.approveSchema, {
    onSuccess: ({ incident_changes }) => {
      onClose();
      const resolved = incident_changes.filter((change) => change.action === "resolved").length;
      toast(
        resolved
          ? `Nouvelle référence enregistrée. ${plural(resolved, "incident résolu", "incidents résolus")}.`
          : "Nouvelle référence enregistrée.",
      );
    },
  });
  return (
    <ConfirmDialog
      title={`Approuver la structure de ${source.name}`}
      confirm="Approuver cette structure"
      busy={approve.isPending}
      onClose={onClose}
      onConfirm={() =>
        approve.mutate({ source: source.id, version: comparison.after_version_id, note })
      }
    >
      <div className="before-after">
        <div>
          <p className="muted small">Référence actuelle</p>
          <Code>{before.fingerprint.slice(0, 12)}</Code>
          <p>{plural(before.fields.length, "champ")}</p>
          <p className="muted small">{formatFull(comparison.before_at)}</p>
        </div>
        <span aria-hidden="true">→</span>
        <div>
          <p className="muted small">Nouvelle référence</p>
          <Code>{after.fingerprint.slice(0, 12)}</Code>
          <p>{plural(after.fields.length, "champ")}</p>
          <p className="muted small">{formatFull(comparison.after_at)}</p>
        </div>
      </div>
      <h3>{plural(mutations.length, "changement accepté", "changements acceptés")}</h3>
      <ul className="rows approve-changes">
        {[...mutations].sort(bySeverity).map((mutation) => (
          <li key={mutation.kind + mutation.field}>
            <Badge mark={changeMark(mutation)}>{labels.mutations[mutation.kind]}</Badge>
            <Code>{mutation.field}</Code>
          </li>
        ))}
      </ul>
      <h3>Conséquences</h3>
      <ul>
        <li>Les prochaines observations seront comparées à cette structure.</li>
        <li>Les incidents de structure qu'elle explique seront résolus.</li>
        <li>La référence actuelle reste consultable dans l'historique.</li>
      </ul>
      <p>Approuver ne corrige pas la source : adaptez d'abord les traitements qui en dépendent.</p>
      <Control label="Note (facultative)" help="Conservée avec la référence.">
        {(props) => (
          <textarea
            {...props}
            rows={2}
            maxLength={500}
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        )}
      </Control>
      <ErrorNotice error={approve.error} />
    </ConfirmDialog>
  );
}
