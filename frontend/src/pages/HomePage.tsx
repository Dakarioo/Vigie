import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate } from "react-router";

import { queries } from "../api/queries";
import { REPOSITORY } from "../app/project";
import { isDemo, isRecorded } from "../app/space";
import logo from "../assets/brand/logo-primary.svg";
import view from "../assets/illustrations/la-vigie.webp";
import bearings from "../assets/motifs/relevements.svg";
import { ButtonLink } from "../components/ui";
import { manifestQuery } from "../features/recorded/RecordedGate";

/** Read while the visitor discovers the page: the Observatoire then opens at once. */
function Preload() {
  useQuery(manifestQuery);
  return null;
}

export function HomePage() {
  const { data: info } = useQuery({ ...queries.info(), enabled: !isRecorded });
  useEffect(() => {
    document.title = "Vigie · Gardez un œil sur vos données";
  }, []);
  if (isDemo && !isRecorded) return <Navigate to="/observatoire" replace />;
  return (
    <main className="home">
      {isRecorded && <Preload />}
      <img className="home-view" src={view} alt="" fetchPriority="high" />
      <div className="home-mist" aria-hidden="true" />
      <header>
        <img src={logo} alt="Vigie" width={188} height={44} />
      </header>
      <div className="home-text">
        <p className="home-eyebrow">
          Observabilité des données <span aria-hidden="true">/</span> Open source
        </p>
        <h1>
          Gardez un œil
          <br /> sur vos données.
        </h1>
        <p>
          Vigie surveille vos API et vos fichiers. Repérez les interruptions, les changements de
          schéma et les données périmées.
        </p>
        <div className="home-actions">
          {isRecorded ? (
            <>
              <ButtonLink to="/observatoire" variant="primary">
                Découvrir la démonstration <span aria-hidden="true">→</span>
              </ButtonLink>
              <ButtonLink to="/installer">Installer Vigie en local</ButtonLink>
            </>
          ) : (
            <>
              <ButtonLink to="/observatoire" variant="primary">
                Ouvrir l'Observatoire <span aria-hidden="true">→</span>
              </ButtonLink>
              {/* Another space: the page is loaded again, no data is shared. */}
              <a className="button button-secondary" href="/demo/observatoire">
                Découvrir la démonstration
              </a>
            </>
          )}
        </div>
      </div>
      <footer>
        <img src={bearings} alt="" width={112} height={56} />
        {isRecorded ? (
          <p>
            Sources simulées, résultats précalculés. Vos propres sources demandent la version
            locale.{" "}
            <a href={REPOSITORY} target="_blank" rel="noreferrer">
              Code source sur GitHub
            </a>
          </p>
        ) : (
          <p>
            Tout reste sur cet ordinateur{info && <span className="data"> · v{info.version}</span>}
          </p>
        )}
      </footer>
    </main>
  );
}
