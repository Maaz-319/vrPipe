"use client";

import { useEffect, useState, type CSSProperties } from "react";
import type { HighlighterCore, ThemeRegistration, ThemedToken } from "shiki/core";

import { cn } from "@/lib/utils";

type Highlighted = { code: string; lines: ThemedToken[][] };

const BENCH_THEME: ThemeRegistration = {
  name: "vrpipe-bench",
  type: "dark",
  colors: { "editor.background": "#16212f", "editor.foreground": "#e4eaf2" },
  tokenColors: [
    { scope: ["comment", "punctuation.definition.comment"], settings: { foreground: "#8c9ab0", fontStyle: "italic" } },
    { scope: ["entity.name.tag", "support.type.property-name"], settings: { foreground: "#e4eaf2" } },
    { scope: ["string", "string.unquoted"], settings: { foreground: "#b9c7d8" } },
    { scope: ["constant.numeric", "constant.language"], settings: { foreground: "#d8c49c" } },
    { scope: ["punctuation", "keyword.control.flow"], settings: { foreground: "#8c9ab0" } },
    { scope: ["variable", "entity.name.type.anchor"], settings: { foreground: "#a9c4e0" } },
  ],
};

let highlighter: Promise<HighlighterCore> | undefined;

function getHighlighter(): Promise<HighlighterCore> {
  highlighter ??= (async () => {
    const [{ createHighlighterCore }, { createJavaScriptRegexEngine }] = await Promise.all([
      import("shiki/core"),
      import("shiki/engine/javascript"),
    ]);
    return createHighlighterCore({
      themes: [BENCH_THEME],
      langs: [import("shiki/langs/yaml.mjs")],
      engine: createJavaScriptRegexEngine(),
    });
  })();
  return highlighter;
}

function tokenStyle(token: ThemedToken): CSSProperties {
  return {
    color: token.color,
    fontStyle: token.fontStyle === 1 ? "italic" : undefined,
  };
}

/** YAML with syntax colors. Tokens render as React text, so untrusted content is never parsed as HTML. */
export function YamlBlock({ code, id, className }: { code: string; id?: string; className?: string }) {
  const [highlighted, setHighlighted] = useState<Highlighted | null>(null);

  useEffect(() => {
    let live = true;
    getHighlighter()
      .then((hl) => {
        const { tokens } = hl.codeToTokens(code, { lang: "yaml", theme: "vrpipe-bench" });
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
      className={cn(
        "max-h-[32rem] overflow-auto rounded-md border border-border bg-chassis p-4 font-mono text-[0.8125rem] leading-relaxed",
        className,
      )}
    >
      <code>
        {lines
          ? lines.map((line, lineNo) => (
              <span key={lineNo}>
                {line.map((token, tokenNo) => (
                  <span key={tokenNo} style={tokenStyle(token)}>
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
