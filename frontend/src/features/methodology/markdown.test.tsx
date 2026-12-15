import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import methodology from "../../../../METHODOLOGY.md?raw";
import { Markdown, parseMarkdown } from "./markdown";

it("reads titles, lists, tables and inline marks", () => {
  const blocks = parseMarkdown(
    "## Période observée\n\nUn **mot** et `code`, [lien](docs/x.md).\n\n- un\n  suite\n- deux\n\n| A | B |\n| --- | --- |\n| 1 | 2 |",
  );
  expect(blocks.map((block) => block.kind)).toEqual(["title", "paragraph", "list", "table"]);
  expect(blocks[0]).toMatchObject({ id: "periode-observee", level: 2 });
  expect(blocks[2]).toMatchObject({ ordered: false, items: ["un suite", "deux"] });
  render(<Markdown blocks={blocks} />);
  expect(screen.getByRole("link", { name: "lien" })).toHaveAttribute(
    "href",
    "https://github.com/Dakarioo/Vigie/blob/main/docs/x.md",
  );
  expect(screen.getByRole("cell", { name: "2" })).toBeInTheDocument();
});

it("leaves no Markdown mark in the real methodology", () => {
  const { container } = render(<Markdown blocks={parseMarkdown(methodology)} />);
  expect(container.textContent).not.toMatch(/\*\*|^#|\]\(|\| ---/m);
  expect(container.querySelectorAll("table").length).toBeGreaterThan(2);
});
