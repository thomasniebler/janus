import React from 'react';
import { ChevronRight } from 'lucide-react';
import type { WikiPageDetail, WikiPageRef } from '../../types';

type RelationsProps = { page: WikiPageDetail; onOpenPage?: (pageId: number) => void };

const PageLink: React.FC<{ target: WikiPageRef; onOpenPage?: (pageId: number) => void }> = ({ target, onOpenPage }) =>
  onOpenPage ? (
    <button type="button" className="text-primary hover:underline" onClick={() => onOpenPage(target.id)}>
      {target.title}
    </button>
  ) : (
    <span>{target.title}</span>
  );

/** Where the page sits: the pages above it, root first. */
export const WikiBreadcrumb: React.FC<RelationsProps> = ({ page, onOpenPage }) =>
  page.ancestors.length === 0 ? null : (
    <nav aria-label="Parent pages" className="text-xs text-gray-500 dark:text-gray-400">
      <ol className="flex flex-wrap items-center gap-1">
        {page.ancestors.map((ancestor) => (
          <li key={ancestor.id} className="flex items-center gap-1">
            <PageLink target={ancestor} onOpenPage={onOpenPage} />
            <ChevronRight size={12} aria-hidden />
          </li>
        ))}
        <li aria-current="page">{page.title}</li>
      </ol>
    </nav>
  );

const RefList: React.FC<{ label: string; refs: WikiPageRef[]; onOpenPage?: (pageId: number) => void }> = ({
  label,
  refs,
  onOpenPage,
}) => (
  <div>
    <h4 className="text-sm font-bold">{label}</h4>
    <ul aria-label={label} className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-sm">
      {refs.map((ref) => (
        <li key={ref.id}>
          <PageLink target={ref} onOpenPage={onOpenPage} />
        </li>
      ))}
    </ul>
  </div>
);

/** The pages around this one: what is filed under it, and the pages that link here. */
export const WikiPageRelations: React.FC<RelationsProps & { withSubpages?: boolean }> = ({ page, withSubpages = true, onOpenPage }) => {
  const subpages = withSubpages ? page.children : [];
  if (subpages.length + page.backlinks.length === 0) return null;
  return (
    <section aria-label="Related pages" className="space-y-3 border-t border-gray-200 dark:border-gray-700 pt-4">
      {subpages.length > 0 && <RefList label="Subpages" refs={subpages} onOpenPage={onOpenPage} />}
      {page.backlinks.length > 0 && <RefList label="Linked from" refs={page.backlinks} onOpenPage={onOpenPage} />}
    </section>
  );
};
