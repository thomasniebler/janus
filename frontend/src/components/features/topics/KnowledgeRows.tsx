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
