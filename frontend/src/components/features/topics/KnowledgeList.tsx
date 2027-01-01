import React, { useState } from 'react';

import { kindLabel, type OverviewKnowledge, type TopicsOverview } from '../../../lib/topicsOverview';
import { GroupBanner } from './GroupBanner';
import { GroupedKnowledge, PutAway } from './GroupedKnowledge';
import { KnowledgeRows } from './KnowledgeRows';
import type { OpenItem } from './useTopicSelection';

type OpenProps = { open: OpenItem | null; onOpen: (item: OpenItem) => void };

const latestFirst = (a: OverviewKnowledge, b: OverviewKnowledge) => b.updated_at.localeCompare(a.updated_at);

const SELECT = 'min-w-0 rounded-xl border border-gray-200 bg-white px-2 py-1.5 text-sm dark:border-gray-700 dark:bg-gray-900';

/** Every entry in one list, by kind and by date or name. */
const PlainList: React.FC<OpenProps & { entries: OverviewKnowledge[] }> = ({ entries, ...shared }) => {
  const [kind, setKind] = useState('');
  const [order, setOrder] = useState<'latest' | 'name'>('latest');
  const kinds = [...new Set(entries.map((entry) => entry.type))].sort();
  const shown = entries
    .filter((entry) => kind === '' || entry.type === kind)
    .sort((a, b) => (order === 'name' ? a.title.localeCompare(b.title) : latestFirst(a, b)));
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <select aria-label="Kind" className={SELECT} value={kind} onChange={(event) => setKind(event.target.value)}>
          <option value="">All kinds ({entries.length})</option>
          {kinds.map((type) => (
            <option key={type} value={type}>
              {kindLabel(type)} ({entries.filter((entry) => entry.type === type).length})
            </option>
          ))}
        </select>
        <select aria-label="Order" className={SELECT} value={order} onChange={(event) => setOrder(event.target.value as 'latest' | 'name')}>
          <option value="latest">Latest first</option>
          <option value="name">A to Z</option>
        </select>
      </div>
      <KnowledgeRows key={`${kind}:${order}`} label="Knowledge" entries={shown} {...shared} />
    </div>
  );
};

type KnowledgeListProps = OpenProps & {
  overview: TopicsOverview;
  /** Opens the groups Janus suggests. */
  onReview: () => void;
};

/** What lasts: concepts, people, places and the rest, under their groups once there are some. */
export const KnowledgeList: React.FC<KnowledgeListProps> = ({ overview, onReview, ...shared }) => {
  const { knowledge, groups, group_suggestions: suggestions } = overview;
  const listed = knowledge.filter((entry) => !entry.put_away);
  const away = knowledge.filter((entry) => entry.put_away);
  if (knowledge.length === 0) {
    return (
      <p className="px-2 py-3 text-sm text-gray-500 dark:text-gray-400">
        Nothing yet. Concepts, people and places that come up often get a page here, and you can add a concept with New.
      </p>
    );
  }
  return (
    <div className="space-y-2">
      <GroupBanner suggestions={suggestions} onReview={onReview} />
      {groups.length > 0 ? (
        <GroupedKnowledge groups={groups} entries={[...listed].sort(latestFirst)} {...shared} />
      ) : (
        <PlainList entries={listed} {...shared} />
      )}
      <PutAway entries={away} {...shared} />
    </div>
  );
};
