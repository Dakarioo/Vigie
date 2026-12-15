import { Link } from "react-router";

import { JOURNAL_MARKS, type Mark } from "../app/labels";
import type { JournalEntry } from "../types/api";
import { cx, Moment } from "./ui";

export interface Event {
  key: string;
  at: string;
  mark: Mark;
  title: string;
  detail?: string | undefined;
  to?: string | undefined;
}

/** Vertical log. The regular spacing gives the order, not the elapsed time. */
export function Timeline({ events, label }: { events: Event[]; label: string }) {
  return (
    <ol className="timeline" aria-label={label}>
      {events.map((event) => (
        <li key={event.key}>
          <Moment at={event.at} />
          <span className={cx("timeline-mark", `text-${event.mark.tone}`)} aria-hidden="true">
            {event.mark.sign}
          </span>
          <div>
            <p className="timeline-title">
              {event.to ? <Link to={event.to}>{event.title}</Link> : event.title}
            </p>
            {event.detail && <p className="timeline-detail">{event.detail}</p>}
          </div>
        </li>
      ))}
    </ol>
  );
}

/** Address of the detail of an entry. */
export function journalTarget(entry: JournalEntry): string | undefined {
  if (entry.incident_id) return `/incidents/${entry.incident_id}`;
  if (!entry.source_id) return undefined;
  if (entry.kind === "mutation" || entry.kind === "baseline") {
    return `/mutations?source=${entry.source_id}`;
  }
  return entry.run_id
    ? `/sources/${entry.source_id}?controle=${entry.run_id}`
    : `/sources/${entry.source_id}`;
}

export const journalEvents = (entries: JournalEntry[]): Event[] =>
  entries.map((entry) => ({
    key: entry.id,
    at: entry.at,
    mark: JOURNAL_MARKS[entry.level],
    title: entry.title,
    detail: [entry.source_name, entry.detail].filter(Boolean).join(" · "),
    to: journalTarget(entry),
  }));
