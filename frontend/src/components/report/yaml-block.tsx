"use client";

import { useEffect, useState, type CSSProperties } from "react";
import type { HighlighterCore, ThemedToken } from "shiki/core";

type TokenStyle = CSSProperties & Record<`--${string}`, string>;
type Highlighted = { code: string; lines: ThemedToken[][] };

let highlighter: Promise<HighlighterCore> | undefined;

function getHighlighter(): Promise<HighlighterCore> {
  highlighter ??= (async () => {
    const [{ createHighlighterCore }, { createJavaScriptRegexEngine }] = await Promise.all([
      import("shiki/core"),
      import("shiki/engine/javascript"),
    ]);
    return createHighlighterCore({
      themes: [import("shiki/themes/github-light.mjs"), import("shiki/themes/github-dark.mjs")],
      langs: [import("shiki/langs/yaml.mjs")],
      engine: createJavaScriptRegexEngine(),
    });
  })();
  return highlighter;
}

function tokenStyle(token: ThemedToken): TokenStyle {
  const style = token.htmlStyle ?? {};
  return { color: style.color, "--shiki-dark": style["--shiki-dark"] ?? "inherit" };
}

/** YAML with syntax colors. Tokens render as React text, so untrusted content is never parsed as HTML. */
export function YamlBlock({ code, id, className }: { code: string; id?: string; className?: string }) {
  const [highlighted, setHighlighted] = useState<Highlighted | null>(null);

  useEffect(() => {
    let live = true;
    getHighlighter()
      .then((hl) => {
        const { tokens } = hl.codeToTokens(code, {
          lang: "yaml",
          themes: { light: "github-light", dark: "github-dark" },
        });
        if (live) setHighlighted({ code, lines: tokens });
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [code]);

  const lines = highlighted?.code === code ? highlighted.lines : null;
  return (
    <pre
      id={id}
      className={`max-h-96 overflow-auto rounded-md bg-muted p-3 font-mono text-xs ${className ?? ""}`}
    >
      <code>
        {lines
          ? lines.map((line, lineNo) => (
              <span key={lineNo}>
                {line.map((token, tokenNo) => (
                  <span key={tokenNo} style={tokenStyle(token)} className="dark:text-(--shiki-dark)!">
                    {token.content}
                  </span>
                ))}
                {"\n"}
              </span>
            ))
          : code}
      </code>
    </pre>
  );
}
