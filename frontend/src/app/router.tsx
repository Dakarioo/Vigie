import {
  createBrowserRouter,
  createHashRouter,
  isRouteErrorResponse,
  Link,
  useRouteError,
} from "react-router";

import { EmptyState, Loading } from "../components/states";
import { PageHeader } from "../components/ui";
import { RecordedGate } from "../features/recorded/RecordedGate";
import { AppShell } from "../layouts/AppShell";
import { HomePage } from "../pages/HomePage";
import { basename, isRecorded } from "./space";

/** Failure of a page, including a file that no longer exists after an update. */
function RouteError() {
  const error = useRouteError();
  const missing = isRouteErrorResponse(error) && error.status === 404;
  return (
    <main className="gate">
      <EmptyState
        image="navigation-interrompue"
        title={missing ? "Cette page n'existe pas" : "Cette page n'a pas pu s'afficher"}
        actions={
          <>
            <button
              type="button"
              className="button button-secondary"
              onClick={() => window.location.reload()}
            >
              Recharger
            </button>
            <Link className="button button-primary" to="/observatoire">
              Ouvrir l'Observatoire
            </Link>
          </>
        }
      />
    </main>
  );
}

const NotFound = () => (
  <>
    <PageHeader title="Page introuvable" />
    <EmptyState
      image="navigation-interrompue"
      title="Cette page n'existe pas"
      actions={
        <Link className="button button-primary" to="/observatoire">
          Ouvrir l'Observatoire
        </Link>
      }
    />
  </>
);

const RecordedShell = () => (
  <RecordedGate>
    <AppShell />
  </RecordedGate>
);

const install = {
  handle: { title: "Installation" },
  lazy: async () => ({ Component: (await import("../pages/InstallPage")).InstallPage }),
};

/**
 * What writes needs the local server. The public demonstration explains it instead. The constant
 * is read here directly: the pages of the other distribution are then left out of the build.
 */
const writing =
  import.meta.env.VITE_APP_MODE === "demo"
    ? [
        "installer",
        "sources/nouvelle",
        "sources/:id/modifier",
        "protocoles/nouveau",
        "protocoles/:id/modifier",
        "configuration",
      ].map((path) => ({ path, ...install }))
    : [
        {
          path: "sources/nouvelle",
          handle: { title: "Nouvelle source" },
          lazy: async () => ({
            Component: (await import("../pages/SourceFormPage")).NewSourcePage,
          }),
        },
        {
          path: "sources/:id/modifier",
          handle: { title: "Modifier une source" },
          lazy: async () => ({
            Component: (await import("../pages/SourceFormPage")).EditSourcePage,
          }),
        },
        {
          path: "protocoles/nouveau",
          handle: { title: "Nouveau protocole" },
          lazy: async () => ({
            Component: (await import("../pages/ProtocolFormPage")).NewProtocolPage,
          }),
        },
        {
          path: "protocoles/:id/modifier",
          handle: { title: "Modifier un protocole" },
          lazy: async () => ({
            Component: (await import("../pages/ProtocolFormPage")).EditProtocolPage,
          }),
        },
        {
          path: "configuration",
          handle: { title: "Configuration" },
          lazy: async () => ({
            Component: (await import("../pages/ConfigurationPage")).ConfigurationPage,
          }),
        },
      ];

export const routes = [
  { path: "/", Component: HomePage, errorElement: <RouteError />, HydrateFallback: Loading },
  {
    Component: isRecorded ? RecordedShell : AppShell,
    errorElement: <RouteError />,
    HydrateFallback: Loading,
    children: [
      {
        path: "observatoire",
        handle: { title: "Observatoire" },
        lazy: async () => ({
          Component: (await import("../pages/ObservatoryPage")).ObservatoryPage,
        }),
      },
      {
        path: "sources",
        handle: { title: "Sources" },
        lazy: async () => ({ Component: (await import("../pages/SourcesPage")).SourcesPage }),
      },
      {
        path: "sources/:id",
        handle: { title: "Source" },
        lazy: async () => ({ Component: (await import("../pages/SourcePage")).SourcePage }),
      },
      {
        path: "signaux",
        handle: { title: "Signaux" },
        lazy: async () => ({ Component: (await import("../pages/SignalsPage")).SignalsPage }),
      },
      {
        path: "mutations",
        handle: { title: "Mutations" },
        lazy: async () => ({ Component: (await import("../pages/MutationsPage")).MutationsPage }),
      },
      {
        path: "incidents/:id?",
        handle: { title: "Incidents" },
        lazy: async () => ({ Component: (await import("../pages/IncidentsPage")).IncidentsPage }),
      },
      {
        path: "protocoles",
        handle: { title: "Protocoles" },
        lazy: async () => ({ Component: (await import("../pages/ProtocolsPage")).ProtocolsPage }),
      },
      {
        path: "methodologie",
        handle: { title: "Méthodologie" },
        lazy: async () => ({
          Component: (await import("../pages/MethodologyPage")).MethodologyPage,
        }),
      },
      {
        path: "a-propos",
        handle: { title: "À propos" },
        lazy: async () => ({ Component: (await import("../pages/AboutPage")).AboutPage }),
      },
      ...writing,
      { path: "*", handle: { title: "Page introuvable" }, Component: NotFound },
    ],
  },
];

/**
 * GitHub Pages only serves the files that exist: the page of the demonstration is written after
 * the « # », which is never sent to the server. Direct links and new readings then always work.
 */
export const createRouter = () =>
  isRecorded ? createHashRouter(routes) : createBrowserRouter(routes, { basename });
