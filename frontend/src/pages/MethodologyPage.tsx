import { useEffect } from "react";
import { Link, useLocation } from "react-router";

import source from "../../../METHODOLOGY.md?raw";
import { PageHeader } from "../components/ui";
import { Markdown, parseMarkdown } from "../features/methodology/markdown";

const [title, ...blocks] = parseMarkdown(source);

export function MethodologyPage() {
  const { hash } = useLocation();
  useEffect(() => {
    const title = hash && document.getElementById(hash.slice(1));
    if (!title) return;
    title.scrollIntoView();
    title.focus({ preventScroll: true });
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
                    <Link to={{ hash: block.id }}>{block.text}</Link>
                  </li>
                ),
            )}
          </ul>
        </nav>
      </div>
    </>
  );
}
