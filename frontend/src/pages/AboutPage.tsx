import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { queries } from "../api/queries";
import { AUTHOR, REPOSITORY } from "../app/project";
import symbol from "../assets/brand/logo-symbol.svg";
import { Definitions, PageHeader, Panel } from "../components/ui";

const External = ({ path = "", children }: { path?: string; children: string }) => (
  <a href={REPOSITORY + path} target="_blank" rel="noreferrer">
    {children}
  </a>
);

/** Distributed with the package, next to what they cover. */
const LICENCES = [
  ["Licence de Cinzel", "cinzel-OFL.txt"],
  ["Licence de Source Sans 3", "source-sans-3-OFL.txt"],
  ["Licence d'IBM Plex Mono", "ibm-plex-mono-OFL.txt"],
  ["Licences des bibliothèques JavaScript", "bibliotheques.txt"],
] as const;

export function AboutPage() {
  const { data: info } = useQuery(queries.info());
  return (
    <>
      <PageHeader title="À propos" />
      <div className="columns">
        <div className="column-main">
          <Panel title="Vigie" className="prose about">
            <img src={symbol} alt="" width={96} height={96} />
            <p>
              Vigie surveille des sources de données externes, API et fichiers JSON ou CSV : leur
              disponibilité, leur latence, leur structure, leur volume et leur fraîcheur.
            </p>
            <h3>Le problème</h3>
            <p>
              Une source peut répondre normalement et pourtant avoir changé : un champ disparaît, un
              nombre devient un texte, un fichier arrive à moitié vide. Les traitements qui en
              dépendent échouent alors plus loin, ou produisent des résultats faux sans échouer.
              Vigie compare chaque réponse à ce qui est attendu et garde la trace des écarts.
            </p>
            <h3>L'univers</h3>
            <p>
              La vigie est le marin qui, depuis le nid-de-pie, observe l'horizon et prévient. Elle
              ne dirige pas le navire : elle dit ce qu'elle voit, et aussi ce qu'elle ne voit pas.
              L'application suit la même règle : une période sans observation reste inconnue.
            </p>
            <h3>Fonctionnement local</h3>
            <p>
              Tout s'exécute sur votre ordinateur : le moteur, la base de données et cette
              interface. Les seules requêtes envoyées à l'extérieur sont celles des sources que vous
              ajoutez. Vigie ne contient ni compte, ni publicité, ni télémétrie.
            </p>
            <p>
              La surveillance s'arrête avec l'application. Vigie ne remplace pas un service
              d'astreinte disponible en permanence.
            </p>
            <h3>Développement assisté par IA</h3>
            <p>
              Le code, la documentation et l'identité visuelle ont été réalisés avec l'assistance
              d'outils d'intelligence artificielle, sous la direction de l'auteur. Le détail est
              dans <External path="/blob/main/AI_USAGE.md">AI_USAGE.md</External>. L'application
              n'utilise aucune intelligence artificielle : ses conclusions viennent des règles
              décrites dans la <Link to="/methodologie">méthodologie</Link>.
            </p>
          </Panel>
        </div>
        <div className="column-side">
          <Panel title="Projet">
            <Definitions
              items={[
                ["Auteur", AUTHOR],
                ["Version", <span className="data">{info?.version ?? "n. d."}</span>],
                ["Licence", <External path="/blob/main/LICENSE">MIT</External>],
                ["Dépôt", <External>github.com/Dakarioo/Vigie</External>],
              ]}
            />
          </Panel>
          <Panel title="Ressources tierces">
            <p>
              Les polices Cinzel, Source Sans 3 et IBM Plex Mono sont distribuées sous licence SIL
              Open Font License 1.1 et servies par l'application.
            </p>
            <ul className="rows">
              {LICENCES.map(([label, file]) => (
                <li key={file}>
                  <a href={`/licences/${file}`} target="_blank" rel="noreferrer">
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>
    </>
  );
}
