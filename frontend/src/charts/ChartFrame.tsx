import type { ReactNode } from "react";

/** Reading of the pointed value, placed above the mark and kept inside the chart. */
export function Tooltip({ x, width, children }: { x: number; width: number; children: ReactNode }) {
  const side = x > width * 0.6 ? "left" : "right";
  return (
    <div
      className={`chart-tooltip chart-tooltip-${side}`}
      role="status"
      style={{ transform: `translateX(${Math.round(x)}px)` }}
    >
      <div>{children}</div>
    </div>
  );
}

export function Legend({ children }: { children: ReactNode }) {
  return <ul className="legend">{children}</ul>;
}

/** Same values as the chart, for those who prefer or need to read them. */
export function ValuesTable({
  caption,
  columns,
  rows,
}: {
  caption: string;
  columns: string[];
  rows: ReactNode[][];
}) {
  return (
    <details className="values-table">
      <summary>Voir les valeurs en tableau</summary>
      {/* A scrollable region needs the focus to be reached with the keyboard (WCAG 2.1.1). */}
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex */}
      <div className="table-scroll" tabIndex={0} role="region" aria-label={caption}>
        <table>
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column} scope="col">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={index}>
                {row.map((cell, position) => (
                  <td key={position}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
