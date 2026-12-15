import { createBrowserRouter, isRouteErrorResponse, Link, useRouteError } from "react-router";

import { EmptyState, Loading } from "../components/states";
import { PageHeader } from "../components/ui";
import { AppShell } from "../layouts/AppShell";
import { HomePage } from "../pages/HomePage";
import { basename } from "./space";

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

export const routes = [
  { path: "/", Component: HomePage, errorElement: <RouteError />, HydrateFallback: Loading },
  {
    Component: AppShell,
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
        path: "sources/nouvelle",
        handle: { title: "Nouvelle source" },
        lazy: async () => ({ Component: (await import("../pages/SourceFormPage")).NewSourcePage }),
      },
      {
        path: "sources/:id",
        handle: { title: "Source" },
        lazy: async () => ({ Component: (await import("../pages/SourcePage")).SourcePage }),
      },
      {
        path: "sources/:id/modifier",
        handle: { title: "Modifier une source" },
        lazy: async () => ({ Component: (await import("../pages/SourceFormPage")).EditSourcePage }),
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
      { path: "*", handle: { title: "Page introuvable" }, Component: NotFound },
    ],
  },
];

export const createRouter = () => createBrowserRouter(routes, { basename });
