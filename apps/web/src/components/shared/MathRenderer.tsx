import * as React from "react";
import katex from "katex";

export interface MathRendererProps {
  math: string;
  block?: boolean;
  className?: string;
}

const KATEX_CACHE_LIMIT = 500;
const katexHtmlCache = new Map<string, string>();

function renderCachedKatex(cleanMath: string, block: boolean): string {
  const key = `${block ? "B" : "I"}:${cleanMath}`;
  const cached = katexHtmlCache.get(key);
  if (cached !== undefined) {
    return cached;
  }
  let rendered: string;
  try {
    rendered = katex.renderToString(cleanMath, {
      displayMode: block,
      throwOnError: false,
      strict: "ignore",
    });
  } catch {
    rendered = cleanMath;
  }
  if (katexHtmlCache.size >= KATEX_CACHE_LIMIT) {
    const oldestKey = katexHtmlCache.keys().next().value;
    if (oldestKey !== undefined) {
      katexHtmlCache.delete(oldestKey);
    }
  }
  katexHtmlCache.set(key, rendered);
  return rendered;
}

export const MathRenderer = React.memo(function MathRenderer({
  math,
  block = false,
  className,
}: MathRendererProps) {
  const html = React.useMemo(() => {
    const cleanMath = math ? math.trim() : "";
    if (!cleanMath || cleanMath === "undefined") {
      return "";
    }
    return renderCachedKatex(cleanMath, block);
  }, [math, block]);

  if (!html) return null;

  if (block) {
    return (
      <div
        className={className}
        dangerouslySetInnerHTML={{ __html: html }}
      />
    );
  }

  return (
    <span
      className={className}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
});
