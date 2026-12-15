import { useState } from "react";
import { Link } from "react-router";

import { recorded } from "../../api/demo/recorded";
import { Dialog } from "../../components/Dialog";
import { Button } from "../../components/ui";
import { useScenario } from "./useScenario";

/** Always visible: nobody should take recorded results for a monitoring in progress. */
export function ScenarioBar() {
  const { id, state, scenario, scenarios, busy, show } = useScenario();
  const [open, setOpen] = useState(false);
  const initial = recorded().default;
  return (
    <div className="banner banner-demo" role="region" aria-label="Mode démonstration">
      <p>
        <strong>Mode démonstration.</strong> Vous consultez une démonstration de Vigie basée sur des
        sources simulées et des résultats précalculés par son moteur Python.{" "}
        <Link to="/installer">Installez la version locale</Link> pour surveiller vos propres sources
        de données.
      </p>
      <div>
        <Button onClick={() => setOpen(true)} aria-haspopup="dialog">
          Scénario : {state.label}
        </Button>
        <Button busy={busy} disabled={id === initial} onClick={() => show(initial)}>
          Réinitialiser
        </Button>
      </div>
      {open && (
        <Dialog title="Scénario de démonstration" onClose={() => setOpen(false)} wide>
          <p>
            Chaque scénario a été enregistré à l'avance à partir du même historique. Il s'applique à
            tous les modules à la fois.
          </p>
          <ol className="demo-events">
            {scenarios.map((item) => (
              <li key={item.state}>
                <div>
                  <p>
                    <strong>
                      {item.number}. {item.label}
                    </strong>
                  </p>
                  <p className="muted">{item.description}</p>
                </div>
                <Button
                  busy={busy}
                  aria-label={`Afficher le scénario ${item.label}`}
                  aria-current={item === scenario || undefined}
                  onClick={() => show(item.state, { onSuccess: () => setOpen(false) })}
                >
                  {item.state === id ? "Affiché" : "Afficher"}
                </Button>
              </li>
            ))}
          </ol>
        </Dialog>
      )}
    </div>
  );
}
