import { actions, useAction } from "../../api/queries";
import { ConfirmDialog } from "../../components/Dialog";
import { ErrorNotice } from "../../components/states";
import { useToast } from "../../components/Toast";

interface DeleteSourceProps {
  id: string;
  name: string;
  onClose: () => void;
  onDeleted: () => void;
}

export function DeleteSource({ id, name, onClose, onDeleted }: DeleteSourceProps) {
  const toast = useToast();
  const remove = useAction(actions.deleteSource, {
    onSuccess: () => {
      onDeleted();
      toast(`${name} et son historique sont supprimés.`, "info");
    },
  });
  return (
    <ConfirmDialog
      title={`Supprimer ${name}`}
      confirm="Supprimer la source et son historique"
      danger
      busy={remove.isPending}
      onClose={onClose}
      onConfirm={() => remove.mutate(id)}
    >
      <p>
        Les vérifications, mesures, mutations, incidents et références de cette source seront
        supprimés. Cette action est définitive.
      </p>
      <p>
        Pour seulement interrompre les vérifications, désactivez la source : son historique reste
        consultable.
      </p>
      <ErrorNotice error={remove.error} />
    </ConfirmDialog>
  );
}
