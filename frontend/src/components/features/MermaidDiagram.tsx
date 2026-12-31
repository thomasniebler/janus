import React, { useContext, useEffect, useId, useRef, useState } from 'react';
import { DEFAULT_UI_VERSION, LIGHT_UI_VERSIONS, UIVersionContext } from '../../contexts/uiVersion';

/**
 * Draws Mermaid source as a diagram in the light or dark scheme of the current shell. The library
 * loads only when a page has a diagram. Until then, and when the source cannot be drawn, the source
 * itself is shown.
 */
export const MermaidDiagram: React.FC<{ source: string }> = ({ source }) => {
  const uiVersion = useContext(UIVersionContext)?.uiVersion ?? DEFAULT_UI_VERSION;
  const dark = !LIGHT_UI_VERSIONS.includes(uiVersion);
  const id = `mermaid-${useId().replace(/[^\w-]/g, '')}`;
  const container = useRef<HTMLDivElement>(null);
  const [drawn, setDrawn] = useState<{ source: string; svg: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    const draw = async () => {
      try {
        const { default: mermaid } = await import('mermaid');
        if (cancelled) return;
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'strict',
          suppressErrorRendering: true,
          theme: dark ? 'dark' : 'default',
          // Mermaid measures the labels itself, so it has to know the shell's font.
          fontFamily: container.current ? getComputedStyle(container.current).fontFamily : undefined,
        });
        const { svg } = await mermaid.render(id, source);
        if (!cancelled) setDrawn({ source, svg });
      } catch (error) {
        console.warn('Could not draw a diagram, showing its source instead.', error);
        if (!cancelled) setDrawn(null);
      }
    };
    void draw();
    return () => {
      cancelled = true;
    };
  }, [dark, id, source]);

  return (
    <div ref={container} className="not-prose my-6 overflow-x-auto">
      {drawn?.source === source ? (
        // Mermaid's strict mode sanitises the SVG, and the source is Janus's own documentation.
        <div className="flex justify-center" data-testid="diagram" dangerouslySetInnerHTML={{ __html: drawn.svg }} />
      ) : (
        <pre className="text-xs whitespace-pre-wrap">
          <code>{source}</code>
        </pre>
      )}
    </div>
  );
};
