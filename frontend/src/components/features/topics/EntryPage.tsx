import React from 'react';
import { ArrowLeft, Trash2 } from 'lucide-react';

import { kindLabel, type OverviewKnowledge, type TopicsOverview } from '../../../lib/topicsOverview';
import { useConfirmDialog } from '../../../hooks/useConfirmDialog';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { WikiPageView } from '../WikiPageView';
import { EntryGroup } from './EntryGroup';
import { EntryTopics } from './TopicBelongings';
import type { OpenItem } from './useTopicSelection';
import { changeError, useLinkChange } from './useTopicsOverview';

/** Deletes an entry that no source mentions, such as a mistyped concept. */
const DeleteEntry: React.FC<{ entryId: number; title: string; onDeleted: () => void }> = ({ entryId, title, onDeleted }) => {
  const remove = useLinkChange(onDeleted);
  const { confirm, dialog } = useConfirmDialog();
  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        isLoading={remove.isPending}
        icon={<Trash2 size={14} className="text-red-500" />}
        onClick={() =>
          confirm({
            title: 'Delete entry?',
            message: `Delete "${title}" and its text? The topics stay.`,
            confirmLabel: 'Delete',
            tone: 'warning',
            onConfirm: () => remove.mutate({ do: 'delete', entryId }),
          })
        }
      >
        Delete {title}
      </Button>
      {remove.isError && (
        <p role="alert" className="text-sm text-red-500">
          {changeError(remove.error)}
        </p>
      )}
      {dialog}
    </>
  );
};

/** What belongs to an entry besides its text: its topics and its group. */
const EntryPlaces: React.FC<{ overview: TopicsOverview; entry: OverviewKnowledge & { id: number }; onOpenTopic: (id: number) => void }> = ({ overview, entry, onOpenTopic }) => (
  <div className="space-y-4">
    {!entry.put_away && <EntryTopics overview={overview} entry={entry} onOpenTopic={onOpenTopic} />}
    <EntryGroup groups={overview.groups} entry={entry} />
  </div>
);

type EntryPageProps = {
  overview: TopicsOverview;
  /** A knowledge entry, or a page whose subject is gone. */
  open: Exclude<OpenItem, { kind: 'topic' }>;
  onLeave: () => void;
  onOpenTopic: (id: number) => void;
  onOpenPage: (pageId: number) => void;
};

/** One piece of lasting knowledge: its text and sources, and the topics it came up in. */
export const EntryPage: React.FC<EntryPageProps> = ({ overview, open, onLeave, onOpenTopic, onOpenPage }) => {
  const entry = overview.knowledge.find((row) => (open.kind === 'entry' ? row.id === open.id : row.page_id === open.id));
  const pageId = open.kind === 'page' ? open.id : (entry?.page_id ?? null);
  const places = entry && entry.id !== null && <EntryPlaces overview={overview} entry={{ ...entry, id: entry.id }} onOpenTopic={onOpenTopic} />;
  return (
    <div className="space-y-4" data-testid="entry-page">
      <Button type="button" variant="ghost" size="sm" className="@3xl:hidden" onClick={onLeave} icon={<ArrowLeft size={14} />}>
        All knowledge
      </Button>
      {open.kind === 'entry' && !entry && (
        <p role="alert" className="text-sm text-amber-700 dark:text-amber-300">
          This entry does not exist.
        </p>
      )}
      {pageId !== null ? (
        <WikiPageView key={pageId} pageId={pageId} kind={entry ? kindLabel(entry.type) : undefined} onOpenPage={onOpenPage}>
          {places}
        </WikiPageView>
      ) : (
        entry && (
          <Card className="space-y-4 p-4 md:p-6">
            <h2 className="text-2xl font-bold">{entry.title}</h2>
            {places}
          </Card>
        )
      )}
      {entry?.can_delete && entry.id !== null && <DeleteEntry entryId={entry.id} title={entry.title} onDeleted={onLeave} />}
    </div>
  );
};
