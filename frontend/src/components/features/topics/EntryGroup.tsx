import React from 'react';
import { Archive, Undo2 } from 'lucide-react';

import type { KnowledgeGroup, OverviewKnowledge } from '../../../lib/topicsOverview';
import { Button } from '../../ui/Button';
import { LinkChips } from './LinkChips';
import { changeError, useLinkChange } from './useTopicsOverview';

const asItem = (group: KnowledgeGroup) => ({ key: String(group.id), title: group.name, kind: 'Group' });

type EntryGroupProps = { groups: KnowledgeGroup[]; entry: OverviewKnowledge & { id: number } };

/** Where an entry stands in the list of knowledge: its group, or put away. */
export const EntryGroup: React.FC<EntryGroupProps> = ({ groups, entry }) => {
  const change = useLinkChange();
  const error = change.isError ? changeError(change.error) : null;
  const moveTo = (group: string | null) => change.mutate({ do: 'place', entryId: entry.id, group });
  if (entry.put_away) {
    return (
      <div className="space-y-2 text-sm">
        <p className="text-gray-500 dark:text-gray-400">Put away: it has no text and is not in the list. The search finds it.</p>
        <Button type="button" variant="outline" size="sm" icon={<Undo2 size={14} />} isLoading={change.isPending} onClick={() => moveTo(null)}>
          Bring back
        </Button>
        {error && (
          <p role="alert" className="text-red-500">
            {error}
          </p>
        )}
      </div>
    );
  }
  const group = groups.find((row) => row.id === entry.group_id);
  return (
    <div className="space-y-2">
      <LinkChips
        title="Group"
        empty="Not in a group yet."
        addLabel={group ? 'Move to another group' : 'Put into a group'}
        createLabel="New group"
        linked={group ? [asItem(group)] : []}
        options={groups.filter((row) => row !== group).map(asItem)}
        disabled={change.isPending}
        error={error}
        onPick={(key) => moveTo(groups.find((row) => String(row.id) === key)?.name ?? null)}
        onCreate={moveTo}
        onRemove={() => moveTo(null)}
      />
      {entry.topic_ids.length === 0 && (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          icon={<Archive size={14} />}
          disabled={change.isPending}
          onClick={() => change.mutate({ do: 'put-away', entryId: entry.id })}
        >
          Put away
        </Button>
      )}
    </div>
  );
};
