"use client";

import { useEffect, useId, useState } from "react";

/**
 * Renders a Mermaid diagram. Model-written diagrams are not always valid, so the
 * source is parsed first; if it does not parse (or render) we show a clear message
 * with the source instead of Mermaid's "Syntax error in text" graphic, and remove
 * the error element Mermaid injects into the page.
 */
export function Mermaid({ source }: { source: string }) {
  const id = useId().replace(/:/g, "");
  const [svg, setSvg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const elementId = `mermaid-${id}`;
    (async () => {
      try {
        const mermaid = (await import("mermaid")).default;
        // securityLevel "strict" disables click handlers and HTML labels in diagrams.
        mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral", suppressErrorRendering: true });
        await mermaid.parse(source); // throws on invalid syntax before anything is rendered
        const result = await mermaid.render(elementId, source);
        if (!cancelled) {
          setSvg(result.svg);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) {
          setSvg(null);
          setError(e instanceof Error ? e.message.split("\n")[0] : "The diagram could not be parsed.");
        }
      } finally {
        // Mermaid leaves a detached error/work element behind when rendering fails.
        document.getElementById(elementId)?.remove();
        document.getElementById(`d${elementId}`)?.remove();
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id, source]);

  if (error) {
    return (
      <div className="diagram-error">
        <p className="muted">This diagram could not be drawn ({error}). The source is shown below.</p>
        <pre className="code">{source}</pre>
      </div>
    );
  }
  if (!svg) return <p className="muted">Rendering diagram...</p>;
  return <div className="diagram" dangerouslySetInnerHTML={{ __html: svg }} />;
}
