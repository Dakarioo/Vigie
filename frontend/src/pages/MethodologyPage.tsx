import { useEffect } from "react";
import { useLocation } from "react-router";

import source from "../../../METHODOLOGY.md?raw";
import { PageHeader } from "../components/ui";
import { Markdown, parseMarkdown } from "../features/methodology/markdown";

const [title, ...blocks] = parseMarkdown(source);

export function MethodologyPage() {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash]);
  return (
    <>
      <PageHeader title={title?.kind === "title" ? title.text : "Méthodologie"} />
      <div className="columns methodology">
        <article className="column-main prose">
          <Markdown blocks={blocks} />
        </article>
        <nav className="column-side contents" aria-label="Sommaire">
          <h2>Sommaire</h2>
          <ul>
            {blocks.map(
              (block) =>
                block.kind === "title" &&
                block.level === 2 && (
                  <li key={block.id}>
                    <a href={`#${block.id}`}>{block.text}</a>
                  </li>
                ),
            )}
          </ul>
        </nav>
      </div>
    </>
  );
}
