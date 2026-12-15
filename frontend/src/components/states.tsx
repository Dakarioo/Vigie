/** What is displayed when there is nothing to display yet, or no longer. */
import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import horizonDegage from "../assets/illustrations/horizon-degage.webp";
import journalVierge from "../assets/illustrations/journal-vierge.webp";
import navigationInterrompue from "../assets/illustrations/navigation-interrompue.webp";
import nouvelleExpedition from "../assets/illustrations/nouvelle-expedition.webp";
import signalRepere from "../assets/illustrations/signal-repere.webp";
import veilleEnCours from "../assets/illustrations/veille-en-cours.webp";
import { Button, cx } from "./ui";

const IMAGES = {
  "horizon-degage": horizonDegage,
  "journal-vierge": journalVierge,
  "navigation-interrompue": navigationInterrompue,
  "nouvelle-expedition": nouvelleExpedition,
  "signal-repere": signalRepere,
  "veille-en-cours": veilleEnCours,
};

interface EmptyStateProps {
  image: keyof typeof IMAGES;
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
  compact?: boolean;
}

export function EmptyState({ image, title, children, actions, compact }: EmptyStateProps) {
  return (
    <div className={cx("empty-state", compact && "empty-state-compact")}>
      <img src={IMAGES[image]} alt="" width={200} height={200} loading="lazy" />
      <div>
        <p className="empty-title">{title}</p>
        {children && <div className="empty-text">{children}</div>}
        {actions && <div className="empty-actions">{actions}</div>}
      </div>
    </div>
  );
}

export function ErrorText({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : "Erreur inattendue.";
  const details = error instanceof ApiError ? error.details : [];
  return (
    <>
      <p>{message}</p>
      {details.length > 0 && (
        <ul>
          {details.map((detail, index) => (
            <li key={index}>
              {detail.field && <code>{detail.field}</code>} {detail.message}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** Refused action. Announced as soon as it appears. */
export function ErrorNotice({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="notice notice-error" role="alert">
      <span aria-hidden="true">×</span>
      <div>
        <ErrorText error={error} />
      </div>
    </div>
  );
}

export function Notice({
  tone = "info",
  children,
}: {
  tone?: "info" | "warning" | "success";
  children: ReactNode;
}) {
  return (
    <div className={`notice notice-${tone}`}>
      <span aria-hidden="true">{{ info: "◇", warning: "△", success: "✓" }[tone]}</span>
      <div>{children}</div>
    </div>
  );
}

export function Loading({ label = "Lecture des relevés…" }: { label?: string }) {
  return (
    <p className="loading" role="status">
      {label}
    </p>
  );
}

interface QueryViewProps<T> {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
  loading?: string;
}

/**
 * Data, loading or error. A failed refresh keeps the last known data: the link indicator of the
 * header already says that they are no longer current.
 */
export function QueryView<T>({ query, children, loading }: QueryViewProps<T>) {
  if (query.data !== undefined) {
    return (
      <div className={cx("query", query.isPlaceholderData && "refreshing")}>
        {children(query.data)}
      </div>
    );
  }
  if (query.isError) {
    const missing = query.error instanceof ApiError && query.error.status === 404;
    return (
      <EmptyState
        image="navigation-interrompue"
        title={missing ? "Introuvable" : "Lecture impossible"}
        actions={!missing && <Button onClick={() => void query.refetch()}>Réessayer</Button>}
      >
        <ErrorText error={query.error} />
      </EmptyState>
    );
  }
  return <Loading label={loading} />;
}
