import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, ScrollRestoration, useLocation, useMatches } from "react-router";

import { useRecorded } from "../api/demo/recorded";
import { queries } from "../api/queries";
import { formatClock, formatDay, formatTime, plural } from "../app/format";
import { useLive } from "../app/live";
import { isDemo, isRecorded, spaceName } from "../app/space";
import logo from "../assets/brand/logo-primary.svg";
import ship from "../assets/illustrations/nouvelle-expedition.webp";
import rose from "../assets/motifs/rose.svg";
import { Icon, type IconName } from "../components/Icon";
import { Button, cx } from "../components/ui";
import { DemoBar } from "../features/demo/DemoBar";
import { MONITOR_LABELS } from "../features/observatory/monitoring";
import { ScenarioBar } from "../features/recorded/ScenarioBar";

const MODULES: { to: string; label: string; icon: IconName }[] = [
  { to: "/observatoire", label: "Observatoire", icon: "observatoire" },
  { to: "/sources", label: "Sources", icon: "sources" },
  { to: "/signaux", label: "Signaux", icon: "signaux" },
  { to: "/mutations", label: "Mutations", icon: "mutations" },
  { to: "/incidents", label: "Incidents", icon: "incidents" },
  { to: "/protocoles", label: "Protocoles", icon: "protocoles" },
];

/** The recording is over: nothing is being monitored. */
const RECORDED = { label: "Résultats enregistrés", tone: "info" } as const;

function Rail({ open, onNavigate }: { open: boolean; onNavigate: () => void }) {
  const { data: status } = useQuery(queries.monitoring());
  const { data: info } = useQuery(queries.info());
  const incidents = status?.active_incidents ?? 0;
  const state = isRecorded
    ? RECORDED
    : status && MONITOR_LABELS[status.external ? "external" : status.state];
  return (
    <div className={cx("rail", open && "rail-open")} id="navigation">
      <Link to="/" className="rail-logo" onClick={onNavigate} aria-label="Vigie, accueil">
        <img src={logo} alt="" width={146} height={34} />
      </Link>
      <nav aria-label="Modules de surveillance">
        <p className="rail-title">Surveillance</p>
        <ul>
          {MODULES.map((item) => (
            <li key={item.to}>
              <NavLink to={item.to} onClick={onNavigate}>
                <Icon name={item.icon} size={22} />
                {item.label}
                {item.to === "/incidents" && incidents > 0 && (
                  <span className="rail-count">
                    {incidents}
                    <span className="sr-only"> {incidents > 1 ? "actifs" : "actif"}</span>
                  </span>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <nav aria-label="Vigie" className="rail-secondary">
        <ul>
          <li>
            {isRecorded ? (
              <NavLink to="/installer" onClick={onNavigate}>
                Installer Vigie
              </NavLink>
            ) : (
              <NavLink to="/configuration" onClick={onNavigate}>
                Configuration
              </NavLink>
            )}
          </li>
          <li>
            <NavLink to="/methodologie" onClick={onNavigate}>
              Méthodologie
            </NavLink>
          </li>
          <li>
            <NavLink to="/a-propos" onClick={onNavigate}>
              À propos
            </NavLink>
          </li>
          {!isDemo && (
            <li>
              {/* Another space: the page is loaded again, no data is shared. */}
              <a href="/demo/observatoire">Mode démonstration</a>
            </li>
          )}
        </ul>
      </nav>
      <img className="rail-ship" src={ship} alt="" width={180} height={180} />
      <div className="rail-status">
        <span className={cx("status-dot", `fill-${state?.tone ?? "neutral"}`)} aria-hidden="true" />
        <div>
          <p>{state?.label ?? "État inconnu"}</p>
          <p className="muted">
            {status
              ? plural(
                  status.enabled_sources,
                  isRecorded ? "source simulée" : "source active",
                  isRecorded ? "sources simulées" : "sources actives",
                )
              : "n. d."}
            {info && ` · v${info.version}`}
          </p>
        </div>
      </div>
    </div>
  );
}

const LINKS = {
  connecting: { label: "Connexion…", tone: "neutral" },
  live: { label: "À jour", tone: "success" },
  lost: { label: "Connexion perdue", tone: "error" },
} as const;

/** Moment of the last answer of the server, and state of the link. */
function Freshness() {
  const { link, refreshedAt } = useLive();
  return (
    <p className="freshness">
      <span className={`status-dot fill-${LINKS[link].tone}`} aria-hidden="true" />
      <span>{LINKS[link].label}</span>
      {refreshedAt && (
        <span className="data">
          <span className="freshness-day">{formatDay(refreshedAt)} </span>
          {formatClock(refreshedAt)} UTC
        </span>
      )}
    </p>
  );
}

/** Moment of the recorded situation: nothing is read again. */
function RecordedMoment() {
  const { state } = useRecorded();
  return (
    <p className="freshness">
      <span className="status-dot fill-info" aria-hidden="true" />
      <span>Résultats enregistrés</span>
      <span className="data">
        <span className="freshness-day">{formatDay(state.now)} </span>
        {formatTime(state.now)} UTC
      </span>
    </p>
  );
}

function usePageName(): string {
  const matches = useMatches();
  const handle = matches[matches.length - 1]?.handle as { title?: string } | undefined;
  return handle?.title ?? "";
}

export function AppShell() {
  const [open, setOpen] = useState(false);
  const page = usePageName();
  const { pathname, hash } = useLocation();
  const { link } = useLive();
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);

  useEffect(() => {
    document.title = `${page ? `${page} · ` : ""}${isDemo ? "Démonstration · " : ""}Vigie`;
  }, [page, pathname]);

  useEffect(() => {
    // After a navigation, the reading starts again from the title of the page.
    if (first.current) first.current = false;
    // An address with an anchor leads to a paragraph, focused by its page.
    else if (!hash) main.current?.querySelector("h1")?.focus({ preventScroll: true });
    // The anchor alone is not another page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);

  return (
    <div className="shell">
      <a
        className="skip-link"
        href="#contenu"
        onClick={(event) => {
          // The address after « # » may already be the page of the router.
          event.preventDefault();
          main.current?.focus();
        }}
      >
        Aller au contenu
      </a>
      <Rail open={open} onNavigate={() => setOpen(false)} />
      {open && (
        <button
          type="button"
          className="rail-veil"
          aria-label="Fermer le menu"
          onClick={() => setOpen(false)}
        />
      )}
      <div className="shell-main">
        <header className="topbar">
          <Button
            variant="quiet"
            className="menu-button"
            aria-expanded={open}
            aria-controls="navigation"
            onClick={() => setOpen(!open)}
          >
            Menu
          </Button>
          <p className="topbar-place">
            <img src={rose} alt="" width={44} height={22} />
            <strong>{spaceName}</strong>
            <span className="topbar-separator">/</span>
            <span className="topbar-page">{page}</span>
          </p>
          {isRecorded ? <RecordedMoment /> : <Freshness />}
        </header>
        {isRecorded ? <ScenarioBar /> : isDemo && <DemoBar />}
        {link === "lost" && (
          <div className="banner banner-error" role="alert">
            Le serveur local ne répond plus. Les valeurs affichées datent de la dernière réponse
            reçue ; la reconnexion est automatique. Si vous avez arrêté « vigie app », la
            surveillance lancée par l'application est arrêtée aussi.
          </div>
        )}
        <main id="contenu" ref={main} tabIndex={-1}>
          <Outlet />
        </main>
      </div>
      <ScrollRestoration />
    </div>
  );
}
