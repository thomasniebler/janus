import React from 'react';
import { ChevronRight } from 'lucide-react';

/** Fields with a good default, behind one line that opens them. */
export const FoldedFields: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <details className="group">
    <summary className="flex min-h-11 cursor-pointer list-none items-center gap-1.5 text-sm font-semibold [&::-webkit-details-marker]:hidden">
      <ChevronRight size={16} aria-hidden className="shrink-0 transition-transform group-open:rotate-90" />
      {label}
    </summary>
    <div className="mt-2">{children}</div>
  </details>
);
