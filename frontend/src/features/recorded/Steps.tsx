import { Link } from "react-router";

import { Button } from "../../components/ui";
import { useScenario } from "./useScenario";

/** What happened next in this scenario, as decided and recorded with the engine. */
export function Steps() {
  const { state, busy, show } = useScenario();
  if (state.steps.length === 0) {
    return (
      <p className="muted small">
        Fin de ce scénario. Pour prendre vos propres décisions,{" "}
        <Link to="/installer">installez la version locale</Link>.
      </p>
    );
  }
  return (
    <div className="decision">
      <p>Suite enregistrée de ce scénario :</p>
      {state.steps.map((step) => (
        <Button key={step.to} variant="primary" busy={busy} onClick={() => show(step.to)}>
          {step.label}
        </Button>
      ))}
      <p className="muted small">
        Le moteur a réellement appliqué cette étape pendant la génération. Rien n'est modifié ici.
      </p>
    </div>
  );
}
