import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";

import { actions, queries, useAction } from "../api/queries";
import { formatDuration, plural } from "../app/format";
import { defaults } from "../app/labels";
import { isRecorded } from "../app/space";
import { ConfirmDialog } from "../components/Dialog";
import { EmptyState, ErrorNotice, Notice, QueryView } from "../components/states";
import { useToast } from "../components/Toast";
import {
  Badge,
  Button,
  ButtonLink,
  Definitions,
  FilterTabs,
  Moment,
  PageHeader,
  Panel,
} from "../components/ui";
import { CHECKS, RETRY } from "../features/config/fields";
import { getPath, toDisplay } from "../features/config/values";
import { useFilters } from "../hooks/useFilters";
import type { ProtocolView } from "../types/api";

export function ProtocolsPage() {
  const protocols = useQuery(queries.protocols());
  const { get, set } = useFilters();
  return (
    <>
      <PageHeader
        title="Protocoles"
        intro="Un protocole réunit des règles de surveillance réutilisables par plusieurs sources."
      >
        {isRecorded ? (
          <ButtonLink to="/installer">Créer vos propres protocoles</ButtonLink>
        ) : (
          <ButtonLink to="/protocoles/nouveau" variant="primary">
            Créer un protocole
          </ButtonLink>
        )}
      </PageHeader>
      <QueryView query={protocols}>
        {(items) => {
          const selected = items.find((item) => item.effective.id === get("protocole")) ?? items[0];
          if (!selected) return <EmptyState image="journal-vierge" title="Aucun protocole." />;
          return (
            <>
              <FilterTabs
                label="Protocole affiché"
                value={selected.effective.id}
                items={items.map((item) => ({
                  value: item.effective.id,
                  label: (
                    <>
                      {item.effective.name} <span className="data">{item.used_by.length}</span>
                    </>
                  ),
                }))}
                onChange={(value) => set({ protocole: value })}
              />
              <Protocol key={selected.effective.id} protocol={selected} all={items} />
            </>
          );
        }}
      </QueryView>
    </>
  );
}

function Protocol({ protocol, all }: { protocol: ProtocolView; all: ProtocolView[] }) {
  const [deleting, setDeleting] = useState(false);
  const { effective, builtin, used_by: users, extended_by: children } = protocol;
  const parent = all.find((item) => item.effective.id === effective.extends);
  const used = users.length > 0 || children.length > 0;
  const enabled = (id: string) => getPath(effective, `checks.${id}.enabled`) === true;
  const facts: [ReactNode, ReactNode][] = [
    [
      "Fréquence",
      <span className="data">
        {effective.interval_seconds
          ? formatDuration(effective.interval_seconds)
          : `${formatDuration(defaults.intervalSeconds)} (par défaut)`}
      </span>,
    ],
    ...RETRY.map((field): [ReactNode, ReactNode] => [
      field.label,
      <span className="data">{toDisplay(field, getPath(effective, field.path))}</span>,
    ]),
  ];
  if (parent) {
    facts.push([
      "Base",
      <Link to={`/protocoles?protocole=${parent.effective.id}`}>{parent.effective.name}</Link>,
    ]);
  }
  if (!builtin) facts.push(["Modifié", <Moment at={protocol.updated_at} />]);
  return (
    <div className="columns">
      <div className="column-main">
        <Panel
          title={effective.name}
          note={
            <Badge mark={{ tone: builtin ? "info" : "neutral", sign: builtin ? "◇" : "·" }}>
              {builtin ? "Prédéfini" : "Personnalisé"}
            </Badge>
          }
        >
          {effective.description && <p>{effective.description}</p>}
          <Definitions items={facts} />
        </Panel>
        <Panel title="Règles de surveillance">
          <div className="checks-editor">
            {CHECKS.map((check) => (
              <details key={check.id} open={enabled(check.id)}>
                <summary>
                  <span>{check.title}</span>
                  <EnabledBadge enabled={enabled(check.id)} />
                </summary>
                <p>{check.explanation}</p>
                <Definitions
                  items={check.fields.map((field) => [
                    field.label,
                    <span className="data">
                      {toDisplay(field, getPath(effective, field.path))}
                    </span>,
                  ])}
                />
                <p className="muted small">{check.consequence}</p>
              </details>
            ))}
          </div>
        </Panel>
      </div>
      <div className="column-side">
        <Panel title="Contrôles activés">
          <ul className="rows">
            {CHECKS.map((check) => (
              <li key={check.id}>
                <span>{check.title}</span>
                <EnabledBadge enabled={enabled(check.id)} />
              </li>
            ))}
          </ul>
          <p className="muted small">
            Chaque contrôle donne sa propre conclusion. Vigie ne calcule aucune note globale de
            fiabilité.
          </p>
        </Panel>
        <Panel title="Sources utilisatrices" note={plural(users.length, "source")}>
          {users.length === 0 ? (
            <p className="muted">Aucune source ne suit ce protocole.</p>
          ) : (
            <ul className="rows">
              {users.map((source) => (
                <li key={source.source_id}>
                  <Link to={`/sources/${source.source_id}`}>{source.name}</Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        {!isRecorded && (
          <Panel title="Actions">
            <div className="stack">
              {!builtin && (
                <ButtonLink to={`/protocoles/${effective.id}/modifier`}>
                  Modifier ce protocole
                </ButtonLink>
              )}
              <ButtonLink to={`/protocoles/nouveau?modele=${effective.id}`}>
                Créer à partir de celui-ci
              </ButtonLink>
              {!builtin && (
                <Button variant="danger" disabled={used} onClick={() => setDeleting(true)}>
                  Supprimer ce protocole
                </Button>
              )}
            </div>
            {builtin ? (
              <p className="muted small">
                Les protocoles prédéfinis sont fixes. Créez le vôtre à partir de l'un d'eux pour
                changer ses seuils.
              </p>
            ) : (
              used && (
                <p className="muted small">
                  Suppression impossible : ce protocole est utilisé
                  {children.length > 0 && ` et sert de base à ${children.join(", ")}`}. Changez
                  d'abord le protocole de ses sources.
                </p>
              )
            )}
          </Panel>
        )}
      </div>
      {deleting && <DeleteProtocol protocol={protocol} onClose={() => setDeleting(false)} />}
    </div>
  );
}

const EnabledBadge = ({ enabled }: { enabled: boolean }) => (
  <Badge mark={enabled ? { tone: "success", sign: "✓" } : { tone: "neutral", sign: "○" }}>
    {enabled ? "Actif" : "Inactif"}
  </Badge>
);

function DeleteProtocol({ protocol, onClose }: { protocol: ProtocolView; onClose: () => void }) {
  const toast = useToast();
  const { set } = useFilters();
  const remove = useAction(actions.deleteProtocol, {
    onSuccess: () => {
      onClose();
      set({ protocole: null });
      toast(`Le protocole ${protocol.effective.name} est supprimé.`, "info");
    },
  });
  return (
    <ConfirmDialog
      title={`Supprimer ${protocol.effective.name}`}
      confirm="Supprimer le protocole"
      danger
      busy={remove.isPending}
      onClose={onClose}
      onConfirm={() => remove.mutate(protocol.effective.id)}
    >
      <p>Aucune source ne l'utilise. Cette action est définitive.</p>
      <Notice>Les historiques et les incidents déjà enregistrés ne changent pas.</Notice>
      <ErrorNotice error={remove.error} />
    </ConfirmDialog>
  );
}
