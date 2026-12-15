/** Elementary pieces of the interface. */
import { useId, type ButtonHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { Link, type LinkProps } from "react-router";

import { formatClock, formatFull, formatMoment } from "../app/format";
import type { Mark, Tone } from "../app/labels";

export const cx = (...names: (string | false | null | undefined)[]) =>
  names.filter(Boolean).join(" ");

export function Badge({ mark, children }: { mark: Mark; children: ReactNode }) {
  return (
    <span className={cx("badge", `tone-${mark.tone}`)}>
      <span aria-hidden="true" className="badge-sign">
        {mark.sign}
      </span>
      {children}
    </span>
  );
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "quiet" | "danger";
  busy?: boolean;
}

/** While an action runs, the button keeps its size and its focus, and ignores the clicks. */
export function Button({ variant = "secondary", busy, children, onClick, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      className={cx("button", `button-${variant}`, rest.className)}
      aria-disabled={busy ? true : undefined}
      aria-busy={busy ? true : undefined}
      onClick={(event) => {
        if (busy) event.preventDefault();
        else onClick?.(event);
      }}
    >
      {children}
    </button>
  );
}

export function ButtonLink({
  variant = "secondary",
  className,
  ...rest
}: LinkProps & { variant?: "primary" | "secondary" | "quiet" }) {
  return <Link {...rest} className={cx("button", `button-${variant}`, className)} />;
}

interface PanelProps {
  title?: ReactNode;
  note?: ReactNode;
  children: ReactNode;
  className?: string;
  level?: 2 | 3;
}

export function Panel({ title, note, children, className, level = 2 }: PanelProps) {
  const id = useId();
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <section className={cx("panel", className)} aria-labelledby={title ? id : undefined}>
      {title && (
        <header className="panel-header">
          <Heading id={id}>{title}</Heading>
          {note && <div className="panel-note">{note}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageHeader({
  title,
  intro,
  children,
}: {
  title: ReactNode;
  intro?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div className="page-title">
        <h1 tabIndex={-1}>{title}</h1>
        {intro && <p>{intro}</p>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </div>
  );
}

interface SelectProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, "onChange"> {
  label: string;
  options: readonly { value: string; label: string }[];
  onChange: (value: string) => void;
  /** Shown above the list instead of being reserved to assistive technologies. */
  visibleLabel?: boolean;
}

export function Select({ label, options, onChange, visibleLabel, ...rest }: SelectProps) {
  const id = useId();
  return (
    <div className={cx("select", visibleLabel && "select-labelled")}>
      <label htmlFor={id} className={visibleLabel ? undefined : "sr-only"}>
        {label}
      </label>
      <select id={id} {...rest} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export interface Figure {
  label: string;
  value: ReactNode;
  unit?: string | undefined;
  tone?: Tone | undefined;
  note?: ReactNode;
}

/** Strip of key figures. An unknown figure is written « n. d. », never zero. */
export function Figures({ items, label }: { items: Figure[]; label: string }) {
  return (
    <dl className="figures" aria-label={label}>
      {items.map((item) => (
        <div key={item.label} className="figure">
          <dt>{item.label}</dt>
          <dd>
            <span className={cx("figure-value", item.tone && `text-${item.tone}`)}>
              {item.value}
              {item.unit && <span className="figure-unit"> {item.unit}</span>}
            </span>
            {item.note && <span className="figure-note">{item.note}</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function Definitions({ items, wide }: { items: [ReactNode, ReactNode][]; wide?: boolean }) {
  return (
    <dl className={cx("definitions", wide && "definitions-wide")}>
      {items.map(([term, value], index) => (
        <div key={index}>
          <dt>{term}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Moment in UTC, complete on hover and for assistive technologies. */
export function Moment({ at, seconds }: { at: string; seconds?: boolean }) {
  return (
    <time dateTime={at} title={formatFull(at)} className="data">
      {seconds ? formatClock(at) : formatMoment(at)}
    </time>
  );
}

export const Missing = ({ children = "n. d." }: { children?: ReactNode }) => (
  <span className="muted data">{children}</span>
);

export function Code({ children }: { children: ReactNode }) {
  return <code className="data">{children}</code>;
}

interface PaginationProps {
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
  label: string;
}

export function Pagination({ page, pageSize, total, onChange, label }: PaginationProps) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total === 0) return null;
  const first = (page - 1) * pageSize + 1;
  return (
    <nav className="pagination" aria-label={label}>
      <p aria-live="polite">
        {first} à {Math.min(page * pageSize, total)} sur {total}
      </p>
      {pages > 1 && (
        <div>
          <Button disabled={page <= 1} onClick={() => onChange(page - 1)}>
            Précédent
          </Button>
          <span className="data">
            {page} / {pages}
          </span>
          <Button disabled={page >= pages} onClick={() => onChange(page + 1)}>
            Suivant
          </Button>
        </div>
      )}
    </nav>
  );
}

interface TabsProps {
  label: string;
  value: string;
  items: { value: string; label: ReactNode }[];
  onChange: (value: string) => void;
}

/** Filters presented as tabs: they are buttons, the content below is the same list. */
export function FilterTabs({ label, value, items, onChange }: TabsProps) {
  return (
    <div className="tabs" role="group" aria-label={label}>
      {items.map((item) => (
        <button
          key={item.value}
          type="button"
          aria-pressed={item.value === value}
          onClick={() => onChange(item.value)}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
