import React, { useMemo } from 'react';
import axios from 'axios';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronRight } from 'lucide-react';
import { wikiApi } from '../../api';
import type { WikiPageDetail, WikiPageRef, WikiPageSummary } from '../../types';
import { subtreeIds } from '../../lib/wikiTree';
import { HelpTip } from '../ui/HelpTip';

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

const errorMessage = (error: unknown) =>
  axios.isAxiosError(error) ? (error.response?.data?.detail ?? error.message) : 'Moving the page failed.';

/** Files the page under another page; the page itself and its subpages are not offered. */
const MoveControl: React.FC<{ page: WikiPageDetail }> = ({ page }) => {
  const queryClient = useQueryClient();
  const { data: pages = [] } = useQuery<WikiPageSummary[]>({
    queryKey: ['wiki-pages', ''],
    queryFn: async () => (await wikiApi.listPages({ query: '' })).data,
  });
  const options = useMemo(() => {
    const blocked = subtreeIds(pages, page.id);
    return pages.filter((other) => !blocked.has(other.id)).sort((a, b) => a.title.localeCompare(b.title));
  }, [pages, page.id]);
  const move = useMutation({
    mutationFn: (parentId: number | null) => wikiApi.movePage(page.id, parentId),
    onSuccess: (response) => {
      queryClient.setQueryData(['wiki-page', page.id], response.data);
      queryClient.invalidateQueries({ queryKey: ['wiki-pages'] });
      queryClient.invalidateQueries({ queryKey: ['wiki-page'] });
      queryClient.invalidateQueries({ queryKey: ['topics'] });
    },
  });
  const parentId = page.parent_id ?? null;
  return (
    <div className="space-y-1">
      <div className="flex items-center gap-1">
        <label className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-bold">Filed under</span>
          <select
            className="rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-dark-bg px-3 py-1.5 text-sm"
            value={parentId ?? ''}
            disabled={move.isPending}
            onChange={(event) => move.mutate(event.target.value ? Number(event.target.value) : null)}
          >
            <option value="">Top level</option>
            {/* The current parent stays selectable even before the page list has loaded. */}
            {parentId !== null && !options.some((option) => option.id === parentId) && page.ancestors.length > 0 && (
              <option value={parentId}>{page.ancestors[page.ancestors.length - 1].title}</option>
            )}
            {options.map((option) => (
              <option key={option.id} value={option.id}>
                {option.title}
              </option>
            ))}
          </select>
        </label>
        {page.subject_type === 'topic' && (
          <HelpTip label="Filed under">Under another topic&apos;s page, this topic becomes its subtopic.</HelpTip>
        )}
      </div>
      {move.isError && (
        <p className="text-sm text-red-600 dark:text-red-400" role="alert">
          {errorMessage(move.error)}
        </p>
      )}
    </div>
  );
};

/** The page's place in the wiki: its parent, its subpages, and the pages that link here. */
export const WikiPageRelations: React.FC<RelationsProps> = ({ page, onOpenPage }) => (
  <section aria-label="Related pages" className="space-y-3 border-t border-gray-200 dark:border-gray-700 pt-4">
    <MoveControl page={page} />
    {page.children.length > 0 && <RefList label="Subpages" refs={page.children} onOpenPage={onOpenPage} />}
    {page.backlinks.length > 0 && <RefList label="Linked from" refs={page.backlinks} onOpenPage={onOpenPage} />}
  </section>
);
