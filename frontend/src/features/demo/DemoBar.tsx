import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { actions, queries, useAction } from "../../api/queries";
import { formatTime } from "../../app/format";
import { Dialog } from "../../components/Dialog";
import { ErrorNotice } from "../../components/states";
import { useToast } from "../../components/Toast";
import { Button } from "../../components/ui";

/** Always visible: nobody should take simulated sources for their own. */
export function DemoBar() {
  const { data: demo } = useQuery(queries.demo());
  const [open, setOpen] = useState(false);
  const toast = useToast();
  const reset = useAction(actions.resetDemo, { setData: ["demo"] });
  const leave = useAction(actions.stopDemo, {
    onSuccess: () => window.location.assign("/observatoire"),
  });
  const event = useAction(actions.demoEvent, {
    setData: ["demo"],
    onSuccess: () => toast("La source simulée a changé et le moteur vient de l'observer.", "info"),
  });
  return (
    <div className="banner banner-demo">
      <p>
        <strong>Mode démonstration.</strong> Six sources simulées sur cet ordinateur, séparées des
        vôtres.{" "}
        {demo?.replayed_from && (
          <>
            L'historique depuis {formatTime(demo.replayed_from)} UTC a été rejoué en accéléré :
            vérifications réelles du moteur, horloge décalée.
          </>
        )}
      </p>
      <div>
        <Button onClick={() => setOpen(true)} disabled={demo?.state !== "ready"}>
          Provoquer un événement
        </Button>
        <Button busy={reset.isPending} onClick={() => reset.mutate()}>
          Réinitialiser
        </Button>
        <Button busy={leave.isPending} onClick={() => leave.mutate()}>
          Quitter
        </Button>
      </div>
      {open && demo && (
        <Dialog title="Provoquer un événement" onClose={() => setOpen(false)}>
          <p>
            Vous modifiez le comportement d'une source simulée. Le moteur la vérifie aussitôt et
            applique ses règles habituelles.
          </p>
          <ul className="demo-events">
            {demo.events.map((item) => (
              <li key={item.id}>
                <p>{item.description}</p>
                <Button
                  busy={event.isPending && event.variables.id === item.id}
                  onClick={() => event.mutate({ id: item.id, active: !item.active })}
                >
                  {item.active ? item.cancel_label : item.label}
                </Button>
              </li>
            ))}
          </ul>
          <ErrorNotice error={event.error} />
        </Dialog>
      )}
    </div>
  );
}
