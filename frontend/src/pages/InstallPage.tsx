import { REPOSITORY } from "../app/project";
import { Code, PageHeader, Panel } from "../components/ui";

const STEPS = [
  ["Installer le paquet", "pip install git+https://github.com/Dakarioo/Vigie.git"],
  ["Ouvrir l'application", "vigie app"],
  ["Ou essayer la démonstration complète", "vigie app --demo"],
] as const;

/** Only in the public demonstration: what it cannot do, and how to do it. */
export function InstallPage() {
  return (
    <>
      <PageHeader
        title="Installer Vigie en local"
        intro="La version complète fonctionne sur votre ordinateur, avec votre propre historique."
      />
      <div className="columns">
        <div className="column-main">
          <Panel title="Installation">
            <ol className="install-steps">
              {STEPS.map(([label, command]) => (
                <li key={command}>
                  <p>{label}</p>
                  <pre className="code-block data">{command}</pre>
                </li>
              ))}
            </ol>
            <p>
              L'application s'ouvre dans votre navigateur, à l'adresse <Code>127.0.0.1:8710</Code>.
              Elle s'arrête avec Ctrl+C.
            </p>
            <p>
              <a href={`${REPOSITORY}#readme`} target="_blank" rel="noreferrer">
                Documentation complète sur GitHub
              </a>
            </p>
          </Panel>
        </div>
        <div className="column-side">
          <Panel title="Nécessaire">
            <ul className="rows">
              <li>Python 3.12 ou plus récent</li>
              <li>Git, pour l'installation depuis GitHub</li>
              <li>Un navigateur récent</li>
            </ul>
            <p className="muted small">
              Node.js n'est pas nécessaire : l'interface est livrée compilée.
            </p>
          </Panel>
          <Panel title="Réservé à la version locale">
            <ul className="rows">
              <li>Ajouter, modifier et supprimer vos sources</li>
              <li>Lancer des vérifications et la surveillance</li>
              <li>Acquitter un incident, approuver une structure</li>
              <li>Créer des protocoles, importer une configuration</li>
            </ul>
          </Panel>
        </div>
      </div>
    </>
  );
}
