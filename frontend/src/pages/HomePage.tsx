import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate } from "react-router";

import { queries } from "../api/queries";
import { isDemo } from "../app/space";
import logo from "../assets/brand/logo-primary.svg";
import view from "../assets/illustrations/la-vigie.webp";
import bearings from "../assets/motifs/relevements.svg";
import { ButtonLink } from "../components/ui";

export function HomePage() {
  const { data: info } = useQuery(queries.info());
  useEffect(() => {
    document.title = "Vigie · Gardez un œil sur vos données";
  }, []);
  if (isDemo) return <Navigate to="/observatoire" replace />;
  return (
    <main className="home">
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
          <ButtonLink to="/observatoire" variant="primary">
            Ouvrir l'Observatoire <span aria-hidden="true">→</span>
          </ButtonLink>
          {/* Another space: the page is loaded again, no data is shared. */}
          <a className="button button-secondary" href="/demo/observatoire">
            Découvrir la démonstration
          </a>
        </div>
      </div>
      <footer>
        <img src={bearings} alt="" width={112} height={56} />
        <p>
          Tout reste sur cet ordinateur{info && <span className="data"> · v{info.version}</span>}
        </p>
      </footer>
    </main>
  );
}
