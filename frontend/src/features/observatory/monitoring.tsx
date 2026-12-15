import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { actions, queries, useAction } from "../../api/queries";
import { plural } from "../../app/format";
import type { Tone } from "../../app/labels";
import { isDemo } from "../../app/space";
import { ConfirmDialog } from "../../components/Dialog";
import { ErrorNotice } from "../../components/states";
import { useToast } from "../../components/Toast";
import { Button, Definitions, Missing, Moment, Panel } from "../../components/ui";
import type { MonitoringStatus, MonitorState } from "../../types/api";

export const MONITOR_LABELS: Record<MonitorState | "external", { label: string; tone: Tone }> = {
  stopped: { label: "Surveillance arrêtée", tone: "neutral" },
  starting: { label: "Démarrage", tone: "info" },
  active: { label: "Surveillance en cours", tone: "success" },
  stopping: { label: "Arrêt en cours", tone: "info" },
  error: { label: "Surveillance interrompue", tone: "error" },
  external: { label: "Surveillée par un autre processus", tone: "info" },
};

const EXTERNAL = {
  cli: "la commande « vigie watch »",
  app: "une autre fenêtre de « vigie app »",
  library: "un programme Python",
};

const DURATION =
  "Elle continue quand vous fermez cet onglet, et s'arrête avec la commande « vigie app » ou quand l'ordinateur s'éteint.";

/** Start, stop and immediate verification. Everything acts on the real scheduler. */
export function MonitoringActions() {
  const { data: status } = useQuery(queries.monitoring());
  const [confirming, setConfirming] = useState(false);
  const toast = useToast();
  const key = { setData: ["monitoring"] };
  const start = useAction(actions.startMonitoring, {
    ...key,
    onSuccess: () => {
      setConfirming(false);
      toast("Surveillance démarrée.");
    },
  });
  const stop = useAction(actions.stopMonitoring, {
    ...key,
    onSuccess: () => toast("Surveillance arrêtée. Plus aucune source n'est vérifiée.", "info"),
  });
  const sweep = useAction(actions.checkAll, {
    onSuccess: (result) =>
      toast(`Vérification lancée sur ${plural(result.sources, "source")}.`, "info"),
  });
  if (!status) return null;
  const changing = status.state === "starting" || status.state === "stopping";
  const error = stop.error ?? sweep.error;
  return (
    <>
      <Button
        busy={sweep.isPending || status.sweeping}
        disabled={status.enabled_sources === 0}
        onClick={() => sweep.mutate()}
      >
        {status.sweeping ? "Vérification en cours" : "Tout vérifier"}
      </Button>
      {status.state === "active" || status.state === "stopping" ? (
        <Button busy={stop.isPending || changing} onClick={() => stop.mutate()}>
          Arrêter la surveillance
        </Button>
      ) : (
        <Button
          variant="primary"
          busy={start.isPending || changing}
          disabled={status.enabled_sources === 0 || status.external !== null}
          onClick={() => setConfirming(true)}
        >
          Démarrer la surveillance
        </Button>
      )}
      {error && (
        <div className="page-error">
          <ErrorNotice error={error} />
        </div>
      )}
      {confirming && (
        <ConfirmDialog
          title="Démarrer la surveillance"
          confirm="Démarrer"
          busy={start.isPending}
          onClose={() => {
            setConfirming(false);
            start.reset();
          }}
          onConfirm={() => start.mutate()}
        >
          <p>
            Vigie va interroger {plural(status.enabled_sources, "source active", "sources actives")}{" "}
            à la fréquence prévue par{" "}
            {status.enabled_sources > 1 ? "leurs protocoles" : "son protocole"}
            {isDemo ? ". Toutes sont simulées sur cet ordinateur." : ", depuis cet ordinateur."}
          </p>
          <p>{DURATION} Les périodes sans surveillance sont signalées comme non observées.</p>
          <ErrorNotice error={start.error} />
        </ConfirmDialog>
      )}
    </>
  );
}

function StateText({ status }: { status: MonitoringStatus }) {
  if (status.external) {
    return (
      <p>
        Ces sources sont déjà vérifiées par {EXTERNAL[status.external.kind]} depuis le{" "}
        <Moment at={status.external.started_at} />. Deux surveillances ne peuvent pas partager la
        même base : arrêtez-la pour reprendre la main ici. Les résultats s'affichent normalement.
      </p>
    );
  }
  if (status.state === "error") return <p className="text-error">{status.error}</p>;
  if (status.state === "active") return <p>{DURATION}</p>;
  return (
    <p>
      Aucune source n'est vérifiée automatiquement. Le temps écoulé depuis la dernière vérification
      est une période non observée, ni bonne ni mauvaise.
    </p>
  );
}

export function MonitoringPanel() {
  const { data: status } = useQuery(queries.monitoring());
  if (!status) return null;
  const { label, tone } = MONITOR_LABELS[status.external ? "external" : status.state];
  return (
    <Panel
      title="Service de surveillance"
      note={
        <>
          <span className={`status-dot fill-${tone}`} aria-hidden="true" /> {label}
        </>
      }
    >
      <StateText status={status} />
      <Definitions
        items={[
          ["Sources actives", <span className="data">{status.enabled_sources}</span>],
          [
            "Vérifications en cours",
            status.running.length ? status.running.map((item) => item.name).join(", ") : "aucune",
          ],
          [
            "Dernière vérification",
            status.last_check_at ? (
              <Moment at={status.last_check_at} seconds />
            ) : (
              <Missing>jamais</Missing>
            ),
          ],
          ...(status.state === "active" && status.started_at
            ? ([["Démarrée", <Moment at={status.started_at} seconds />]] as [
                string,
                React.ReactNode,
              ][])
            : status.last_stopped_at
              ? ([["Dernier arrêt", <Moment at={status.last_stopped_at} />]] as [
                  string,
                  React.ReactNode,
                ][])
              : []),
        ]}
      />
      {status.next_checks.length > 0 && (
        <>
          <h3 className="panel-subtitle">Prochaines vérifications</h3>
          <ul className="next-checks">
            {status.next_checks.map((item) => (
              <li key={item.source_id}>
                <span>{item.name}</span>
                {item.next_run_at ? (
                  <Moment at={item.next_run_at} seconds />
                ) : (
                  <Missing>en attente</Missing>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </Panel>
  );
}
