import React, { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, ChevronRight, FolderPlus } from 'lucide-react';
import { wikiApi } from '../../api';
import { parseServerDate } from '../../lib/serverTime';
import type { WikiPageSummary } from '../../types';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { Input } from '../ui/Input';
import { WikiGroupForm } from './WikiGroupForm';
import { WikiPageView } from './WikiPageView';

const LATEST = 5;
const STEP = 30;
const MUTED = 'text-gray-500 dark:text-gray-400';

type Kind = { id: string; label: string; has: (page: WikiPageSummary) => boolean };
const written = (page: WikiPageSummary) => Boolean(page.synthesized_at) || page.user_edited;
const entity = (type: string, label: string): Kind => ({
  id: type,
  label,
  has: (page) => written(page) && page.subject_type === 'entity' && page.entity_type === type,
});
const KINDS: Kind[] = [
  { id: 'topic', label: 'Topics', has: (page) => written(page) && page.subject_type === 'topic' },
  entity('person', 'People'),
  entity('organization', 'Organizations'),
  entity('project', 'Projects'),
  entity('place', 'Places'),
  entity('product', 'Products'),
  entity('concept', 'Concepts'),
];
const REVIEW: Kind = { id: 'review', label: 'New versions to check', has: (page) => page.pending_proposals > 0 };
const EMPTY: Kind = { id: 'empty', label: 'Not written yet', has: (page) => !written(page) };
const ALL = [...KINDS, REVIEW, EMPTY];

const byTitle = (a: WikiPageSummary, b: WikiPageSummary) => a.title.localeCompare(b.title, undefined, { sensitivity: 'base' });
const byDate = (a: WikiPageSummary, b: WikiPageSummary) => b.updated_at.localeCompare(a.updated_at);

const shortDate = (value: string) =>
  parseServerDate(value)?.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

type RowsProps = { pages: WikiPageSummary[]; current: number | null; onPick: (id: number) => void; label: string };

/** One line per page: title and the day it last changed. */
const Rows: React.FC<RowsProps> = ({ pages, current, onPick, label }) => (
  <ul aria-label={label}>
    {pages.map((page) => (
      <li key={page.id}>
        <button
          type="button"
          onClick={() => onPick(page.id)}
          aria-current={current === page.id ? 'page' : undefined}
          className={`flex w-full items-baseline justify-between gap-3 rounded-lg px-2 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-gray-800 md:py-1.5 ${
            current === page.id ? 'bg-gray-100 font-semibold dark:bg-gray-800' : ''
          }`}
        >
          <span className="truncate">{page.title}</span>
          <span className={`shrink-0 text-xs font-normal ${MUTED}`}>{shortDate(page.updated_at)}</span>
        </button>
      </li>
    ))}
  </ul>
);

const More: React.FC<{ onClick: () => void; children: React.ReactNode }> = ({ onClick, children }) => (
  <button type="button" onClick={onClick} className="flex items-center gap-1 px-2 py-2 text-sm font-medium text-primary">
    {children}
    <ChevronRight size={14} />
  </button>
);

type Props = {
  query: string;
  onQueryChange: (value: string) => void;
  current: number | null;
  onPick: (id: number) => void;
  onClose: () => void;
};

/** Overview of the wiki by kind, one kind as a full list, or the open page (beside its list on wide screens). */
export const WikiBrowser: React.FC<Props> = ({ query, onQueryChange, current, onPick, onClose }) => {
  const [kindId, setKindId] = useState<string | null>(null);
  const [shown, setShown] = useState(STEP);
  const [grouping, setGrouping] = useState(false);
  const { data: pages = [], isLoading, isError } = useQuery<WikiPageSummary[]>({
    queryKey: ['wiki-pages', query],
    queryFn: async () => (await wikiApi.listPages({ query })).data,
  });
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (current !== null || kindId !== null) top.current?.scrollIntoView({ block: 'start' });
  }, [current, kindId]);
  const searching = query.trim() !== '';
  const open = pages.find((page) => page.id === current);
  const kind = ALL.find((item) => item.id === kindId) ?? (open ? ALL.find((item) => item.has(open)) : undefined);
  const openKind = (id: string | null) => {
    setKindId(id);
    setShown(STEP);
  };
  const show = (id: string | null) => {
    openKind(id);
    onClose();
  };
  const search = <Input label="Search pages" value={query} onChange={(event) => onQueryChange(event.target.value)} />;

  if (isLoading) return <p className={`text-sm ${MUTED}`}>Loading pages…</p>;
  if (isError)
    return (
      <p className="text-sm text-red-600 dark:text-red-400" role="alert">
        Could not load the pages.
      </p>
    );

  // One list: search results, or every page of one kind by name.
  const listed = searching ? pages : kind ? pages.filter(kind.has).sort(byTitle) : [];
  const list = (searching || kind) && (
    <Card className="space-y-2 p-3 @3xl:sticky @3xl:top-4 @3xl:max-h-[calc(100vh-7rem)] @3xl:overflow-y-auto">
      {search}
      <div className="flex items-center gap-1">
        {!searching && (
          <button type="button" aria-label="All kinds" onClick={() => show(null)} className={`rounded p-1 ${MUTED}`}>
            <ArrowLeft size={16} />
          </button>
        )}
        <h3 className="text-sm font-semibold">
          {searching ? 'Found' : kind?.label} <span className={`font-normal ${MUTED}`}>{listed.length}</span>
        </h3>
      </div>
      <Rows label="Wiki pages" pages={listed.slice(0, shown)} current={current} onPick={onPick} />
      {listed.length > shown && (
        <Button type="button" variant="ghost" className="w-full" onClick={() => setShown(shown + STEP)}>
          Show {Math.min(STEP, listed.length - shown)} more
        </Button>
      )}
    </Card>
  );

  if (current !== null)
    return (
      <div className="grid items-start gap-4 @3xl:grid-cols-[19rem_1fr]">
        <div className="hidden @3xl:block">{list}</div>
        <div ref={top} className="min-w-0 scroll-mt-4 space-y-2">
          <button type="button" onClick={onClose} className="flex items-center gap-1 py-1 text-sm font-medium text-primary @3xl:hidden">
            <ArrowLeft size={16} /> {searching ? 'Found' : kindId ? kind?.label : 'Wiki'}
          </button>
          <WikiPageView key={current} pageId={current} onOpenPage={onPick} />
        </div>
      </div>
    );
  if (searching || kindId) return <div ref={top} className="max-w-3xl scroll-mt-4">{list}</div>;

  const review = pages.filter(REVIEW.has);
  const empty = pages.filter(EMPTY.has).length;
  return (
    <div ref={top} className="scroll-mt-24 space-y-4">
      <div className="flex items-end gap-2">
        <div className="min-w-0 max-w-xl flex-1">{search}</div>
        <Button type="button" variant="ghost" icon={<FolderPlus size={16} />} onClick={() => setGrouping(true)}>
          New group
        </Button>
      </div>
      {grouping && <WikiGroupForm pages={pages} onCancel={() => setGrouping(false)} onCreated={onPick} />}
      <div className="grid items-start gap-4 @lg:grid-cols-2 @4xl:grid-cols-3">
        {[...(review.length ? [REVIEW] : []), ...KINDS].map((item) => {
          const own = pages.filter(item.has).sort(byDate);
          if (own.length === 0) return null;
          return (
            <Card key={item.id} className="p-3">
              <h3 className="px-2 pb-1 text-sm font-semibold">
                {item.label} <span className={`font-normal ${MUTED}`}>{own.length}</span>
              </h3>
              <Rows label={item.label} pages={own.slice(0, LATEST)} current={null} onPick={onPick} />
              {own.length > LATEST && <More onClick={() => openKind(item.id)}>All {own.length}</More>}
            </Card>
          );
        })}
      </div>
      {empty > 0 && <More onClick={() => openKind('empty')}>{empty} pages have no text yet</More>}
    </div>
  );
};
