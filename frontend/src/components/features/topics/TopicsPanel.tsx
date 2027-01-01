import React from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';

import { wikiApi } from '../../../api';
import { kindLabel, searchOverview, type OverviewTopic, type TopicsOverview } from '../../../lib/topicsOverview';
import type { TopicStatus } from '../../../types';
import { Card } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { GroupReview } from './GroupReview';
import { KnowledgeList } from './KnowledgeList';
import { KnowledgeRows } from './KnowledgeRows';
import { ListRow } from './listRows';
import { FIRST_ROWS, statusLabels } from './topicWords';
import { TopicList } from './TopicList';
import type { ListView, OpenItem } from './useTopicSelection';

type SharedProps = { overview: TopicsOverview; open: OpenItem | null; onOpen: (item: OpenItem) => void };

const HEADING = 'px-2 pt-1 text-xs font-semibold text-gray-500 dark:text-gray-400';

const TopicHits: React.FC<Omit<SharedProps, 'overview'> & { topics: OverviewTopic[] }> = ({ topics, open, onOpen }) => (
  <ul aria-label="Topics found">
    {topics.map((topic) => (
      <li key={topic.id} className="flex" data-ui-item={`topic:${topic.id}`}>
        <ListRow
          title={topic.title}
          detail={statusLabels[topic.status]}
          isOpen={open?.kind === 'topic' && open.id === topic.id}
          onOpen={() => onOpen({ kind: 'topic', id: topic.id })}
        />
      </li>
    ))}
  </ul>
);

/** What a search finds in both lists, by name and in the text of the pages. */
const SearchResults: React.FC<SharedProps & { query: string }> = ({ overview, query, open, onOpen }) => {
  const { data: pages = [] } = useQuery({
    queryKey: ['wiki-pages', query.trim()],
    queryFn: async () => (await wikiApi.listPages({ query: query.trim() })).data,
    placeholderData: keepPreviousData,
  });
  const found = searchOverview(overview, query, pages.map((page) => page.id));
  if (found.topics.length + found.knowledge.length === 0) {
    return <p className="px-2 py-3 text-sm text-gray-500 dark:text-gray-400">Nothing matches this search.</p>;
  }
  return (
    <div className="space-y-2">
      {found.topics.length > 0 && <h3 className={HEADING}>Topics</h3>}
      <TopicHits topics={found.topics} open={open} onOpen={onOpen} />
      {found.knowledge.length > 0 && <h3 className={HEADING}>Knowledge</h3>}
      <KnowledgeRows key={query} label="Knowledge found" entries={found.knowledge} open={open} onOpen={onOpen} />
    </div>
  );
};

/** The pages with a new text Janus proposes, whichever list they are in. */
const ToCheck: React.FC<SharedProps> = ({ overview, open, onOpen }) => {
  const waiting = [
    ...overview.topics.map((row) => ({ row, kind: 'Topic', item: { kind: 'topic', id: row.id } as OpenItem })),
    ...overview.knowledge.map((row) => ({
      row,
      kind: kindLabel(row.type),
      item: (row.id === null ? { kind: 'page', id: row.page_id ?? 0 } : { kind: 'entry', id: row.id }) as OpenItem,
    })),
  ].filter(({ row }) => row.pending_proposals > 0);
  if (waiting.length === 0) return null;
  return (
    <section aria-label="New versions to check" className="border-b border-gray-200 pb-2 dark:border-gray-700">
      <h3 className={HEADING}>New versions to check ({waiting.length})</h3>
      <ul>
        {waiting.slice(0, FIRST_ROWS).map(({ row, kind, item }) => (
          <li key={`${item.kind}-${item.id}`} className="flex">
            <ListRow title={row.title} detail={kind} isOpen={open?.kind === item.kind && open.id === item.id} onOpen={() => onOpen(item)} />
          </li>
        ))}
      </ul>
    </section>
  );
};

const VIEWS: { id: ListView; label: string }[] = [
  { id: 'topics', label: 'Topics' },
  { id: 'knowledge', label: 'Knowledge' },
];

type TopicsPanelProps = SharedProps & {
  view: ListView;
  onView: (view: ListView) => void;
  query: string;
  onQuery: (query: string) => void;
  unfolded: TopicStatus | 'all';
  onUnfold: (status: TopicStatus | 'all') => void;
  onConfirm: (topicId: number) => void;
};

/** One search over everything, and the switch between what is going on and what lasts. */
export const TopicsPanel: React.FC<TopicsPanelProps> = ({ overview, open, onOpen, view, onView, query, onQuery, unfolded, onUnfold, onConfirm }) => {
  const shared = { overview, open, onOpen };
  if (view === 'groups' && query.trim() === '') {
    return (
      <Card className="p-3">
        <GroupReview overview={overview} onLeave={() => onView('knowledge')} />
      </Card>
    );
  }
  return (
    <Card className="space-y-3 p-3">
      <Input aria-label="Search topics and knowledge" placeholder="Search topics, people, concepts" value={query} onChange={(event) => onQuery(event.target.value)} />
      {query.trim() !== '' ? (
        <SearchResults {...shared} query={query} />
      ) : (
        <>
          <div role="group" aria-label="Which list" className="grid grid-cols-2 gap-1 rounded-xl border border-gray-200 p-1 dark:border-gray-700">
            {VIEWS.map(({ id, label }) => (
              <button
                key={id}
                type="button"
                aria-pressed={view === id}
                onClick={() => onView(id)}
                className={`rounded-lg px-2 py-1.5 text-sm ${view === id ? 'bg-gray-100 font-semibold text-primary dark:bg-gray-800' : 'text-gray-500 dark:text-gray-400'}`}
              >
                {label}
              </button>
            ))}
          </div>
          <ToCheck {...shared} />
          {view === 'topics' ? (
            <TopicList {...shared} unfolded={unfolded} onUnfold={onUnfold} onConfirm={onConfirm} />
          ) : (
            <KnowledgeList {...shared} onReview={() => onView('groups')} />
          )}
        </>
      )}
    </Card>
  );
};
