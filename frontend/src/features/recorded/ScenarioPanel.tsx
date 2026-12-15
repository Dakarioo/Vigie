import { Link } from "react-router";

import { formatFull } from "../../app/format";
import { Panel, Select } from "../../components/ui";
import { Steps } from "./Steps";
import { useScenario } from "./useScenario";

/** Choice and explanation of the recorded situation, at the place of the monitoring service. */
export function ScenarioPanel() {
  const { state, scenario, scenarios, exact, show } = useScenario();
  return (
    <Panel title="Scénario de démonstration">
      <Select
        label="Scénario affiché"
        visibleLabel
        value={scenario?.state}
        options={scenarios.map((item) => ({
          value: item.state,
          label: `${item.number}. ${item.label}`,
        }))}
        onChange={(value) => show(value)}
      />
      {!exact && (
        <p>
          <strong>Étape : {state.label}.</strong>
        </p>
      )}
      <p>{scenario?.description}</p>
      <ul className="rows">
        {scenario?.links.map(([label, to]) => (
          <li key={label}>
            <Link to={to}>{label}</Link>
          </li>
        ))}
      </ul>
      <Steps />
      <p className="muted small">
        Situation au {formatFull(state.now)}. Aucune vérification n'a lieu dans votre navigateur.
      </p>
    </Panel>
  );
}
