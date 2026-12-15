/**
 * Reading of METHODOLOGY.md: titles, paragraphs, lists, tables, code, bold text and links. The
 * page displays the very file of the repository, so both can never say different things.
 */
import type { ReactNode } from "react";

import { REPOSITORY } from "../../app/project";

export type Block =
  | { kind: "title"; level: number; text: string; id: string }
  | { kind: "paragraph"; text: string }
  | { kind: "list"; ordered: boolean; items: string[] }
  | { kind: "table"; header: string[]; rows: string[][] };

/** Same anchors as on GitHub, without accents. */
export const anchor = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9 -]/g, "")
    .trim()
    .replace(/ +/g, "-");

const cells = (line: string) =>
  line
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((cell) => cell.trim());

export function parseMarkdown(source: string): Block[] {
  const blocks: Block[] = [];
  for (const part of source.replace(/\r\n/g, "\n").split(/\n{2,}/)) {
    const lines = part.split("\n").filter(Boolean);
    const first = lines[0];
    if (first === undefined) continue;
    const title = /^(#{1,3}) (.+)$/.exec(first);
    const item = /^(- |\d+\. )/;
    if (title?.[1] && title[2]) {
      blocks.push({ kind: "title", level: title[1].length, text: title[2], id: anchor(title[2]) });
    } else if (first.startsWith("|")) {
      const [header = "", , ...rows] = lines;
      blocks.push({ kind: "table", header: cells(header), rows: rows.map(cells) });
    } else if (item.test(first)) {
      const items: string[] = [];
      for (const line of lines) {
        if (item.test(line)) items.push(line.replace(item, ""));
        else items.push(`${items.pop() ?? ""} ${line.trim()}`);
      }
      blocks.push({ kind: "list", ordered: /^\d/.test(first), items });
    } else {
      blocks.push({ kind: "paragraph", text: lines.join(" ") });
    }
  }
  return blocks;
}

const INLINE = /`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)]+)\)/g;

function Inline({ text }: { text: string }): ReactNode {
  const parts: ReactNode[] = [];
  let position = 0;
  for (const match of text.matchAll(INLINE)) {
    const [all, code, strong, label, target] = match;
    parts.push(text.slice(position, match.index));
    if (code) parts.push(<code key={match.index}>{code}</code>);
    else if (strong) parts.push(<strong key={match.index}>{strong}</strong>);
    else if (label && target) {
      // A relative link points to another file of the repository.
      const href = /^https?:/.test(target) ? target : `${REPOSITORY}/blob/main/${target}`;
      parts.push(
        <a key={match.index} href={href} target="_blank" rel="noreferrer">
          {label}
        </a>,
      );
    }
    position = match.index + all.length;
  }
  parts.push(text.slice(position));
  return <>{parts}</>;
}

export function Markdown({ blocks }: { blocks: Block[] }) {
  return blocks.map((block, index) => {
    switch (block.kind) {
      case "title": {
        const Heading = block.level === 3 ? "h3" : "h2";
        return (
          <Heading key={index} id={block.id} tabIndex={-1}>
            {block.text}
          </Heading>
        );
      }
      case "paragraph":
        return (
          <p key={index}>
            <Inline text={block.text} />
          </p>
        );
      case "list": {
        const List = block.ordered ? "ol" : "ul";
        return (
          <List key={index}>
            {block.items.map((item) => (
              <li key={item}>
                <Inline text={item} />
              </li>
            ))}
          </List>
        );
      }
      case "table":
        return (
          // A scrollable region needs the focus to be reached with the keyboard (WCAG 2.1.1).
          <div
            key={index}
            className="table-scroll"
            // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
            tabIndex={0}
            role="region"
            aria-label={`Tableau : ${block.header.join(", ").replaceAll("`", "")}`}
          >
            <table className="table">
              <thead>
                <tr>
                  {block.header.map((cell) => (
                    <th key={cell} scope="col">
                      <Inline text={cell} />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {block.rows.map((row) => (
                  <tr key={row[0]}>
                    {row.map((cell, column) => (
                      <td key={column} className="cell-wrap">
                        <Inline text={cell} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
    }
  });
}
