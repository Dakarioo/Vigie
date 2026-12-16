import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { recorded } from "../api/demo/recorded";
import { queries } from "../api/queries";
import { formatDay } from "../app/format";
import { AUTHOR, REPOSITORY } from "../app/project";
import { isRecorded } from "../app/space";
import symbol from "../assets/brand/logo-symbol.svg";
import { Definitions, PageHeader, Panel } from "../components/ui";

const External = ({ path = "", children }: { path?: string; children: string }) => (
  <a href={REPOSITORY + path} target="_blank" rel="noreferrer">
    {children}
  </a>
);

const RecordingDay = () => <span className="data">{formatDay(recorded().generated_at)}</span>;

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
            {isRecorded && (
              <>
                <h3>Cette démonstration</h3>
                <p>
                  Les six sources sont simulées. Le moteur Python de Vigie les a réellement
                  vérifiées, puis ses résultats ont été enregistrés dans des fichiers publiés avec
                  cette page. Votre navigateur lit ces fichiers et ne contacte aucune source.
                </p>
                <p>
                  Le site est hébergé par GitHub Pages. Vigie n'y ajoute ni compte, ni cookie, ni
                  mesure d'audience. GitHub, en tant qu'hébergeur, enregistre l'adresse IP des
                  visiteurs pour des raisons de sécurité.
                </p>
              </>
            )}
            <h3>{isRecorded ? "Fonctionnement de la version locale" : "Fonctionnement local"}</h3>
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
                ...(isRecorded
                  ? ([["Données générées le", <RecordingDay />]] as [string, ReactNode][])
                  : []),
                ["Dépôt", <External>github.com/Dakarioo/Vigie</External>],
              ]}
            />
          </Panel>
          {isRecorded && (
            <Panel title="Mentions du site">
              <Definitions
                items={[
                  ["Éditeur", AUTHOR],
                  [
                    "Hébergeur",
                    "GitHub, Inc., 88 Colin P. Kelly Jr. St., San Francisco, CA 94107, États-Unis",
                  ],
                ]}
              />
            </Panel>
          )}
          <Panel title="Ressources graphiques">
            <p>
              Le logo, les icônes et les motifs ont été dessinés pour Vigie avec l'assistance d'une
              IA. Les droits du logo sont réservés. Les illustrations sont des images générées par
              IA, sous licence CC BY 4.0.{" "}
              <External path="/blob/main/docs/design/ASSET_LICENSES.md">Origine et droits</External>
            </p>
          </Panel>
          <Panel title="Ressources tierces">
            <p>
              Les polices Cinzel, Source Sans 3 et IBM Plex Mono sont distribuées sous licence SIL
              Open Font License 1.1 et servies par l'application.
            </p>
            <ul className="rows">
              {LICENCES.map(([label, file]) => (
                <li key={file}>
                  <a
                    href={`${import.meta.env.BASE_URL}licences/${file}`}
                    target="_blank"
                    rel="noreferrer"
                  >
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
