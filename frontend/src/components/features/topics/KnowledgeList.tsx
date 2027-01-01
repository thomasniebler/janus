import React, { useState } from 'react';

import { kindLabel, type OverviewKnowledge } from '../../../lib/topicsOverview';
import { ListRow, MoreRows } from './listRows';
import { FIRST_ROWS, MORE_ROWS, proposalNote } from './topicWords';
import type { OpenItem } from './useTopicSelection';

type RowsProps = { label: string; entries: OverviewKnowledge[]; open: OpenItem | null; onOpen: (item: OpenItem) => void };

/** Knowledge entries in steps; a new filter or order starts again at the top. */
export const KnowledgeRows: React.FC<RowsProps> = ({ label, entries, open, onOpen }) => {
  const [shown, setShown] = useState(FIRST_ROWS);
  return (
    <>
      <ul aria-label={label}>
        {entries.slice(0, shown).map((entry) => {
          const item: OpenItem | null =
            entry.id !== null ? { kind: 'entry', id: entry.id } : entry.page_id !== null ? { kind: 'page', id: entry.page_id } : null;
          return (
            <li key={entry.id ?? `page-${entry.page_id}`} className="flex">
              <ListRow
                title={entry.title}
                detail={kindLabel(entry.type)}
                alert={proposalNote(entry.pending_proposals)}
                note={entry.written ? null : 'no text yet'}
                isOpen={item !== null && open?.kind === item.kind && open.id === item.id}
                onOpen={() => item && onOpen(item)}
              />
            </li>
          );
        })}
      </ul>
      <MoreRows hidden={entries.length - shown} what="entries" onMore={() => setShown(shown + MORE_ROWS)} />
    </>
  );
};

const SELECT = 'min-w-0 rounded-xl border border-gray-200 bg-white px-2 py-1.5 text-sm dark:border-gray-700 dark:bg-gray-900';

/** What lasts: concepts, people, places and the rest, by kind and by date or name. */
export const KnowledgeList: React.FC<Omit<RowsProps, 'label'>> = ({ entries, ...shared }) => {
  const [kind, setKind] = useState('');
  const [order, setOrder] = useState<'latest' | 'name'>('latest');
  const kinds = [...new Set(entries.map((entry) => entry.type))].sort();
  const shown = entries
    .filter((entry) => kind === '' || entry.type === kind)
    .sort((a, b) => (order === 'name' ? a.title.localeCompare(b.title) : b.updated_at.localeCompare(a.updated_at)));
  if (entries.length === 0) {
    return (
      <p className="px-2 py-3 text-sm text-gray-500 dark:text-gray-400">
        Nothing yet. Concepts, people and places that come up often get a page here, and you can add a concept with New.
      </p>
    );
  }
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
