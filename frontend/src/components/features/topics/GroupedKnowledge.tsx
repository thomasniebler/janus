import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ChevronDown, ChevronRight } from 'lucide-react';

import { topicsOverviewApi, type KnowledgeGroup, type OverviewKnowledge } from '../../../lib/topicsOverview';
import { Button } from '../../ui/Button';
import { Input } from '../../ui/Input';
import { KnowledgeRows } from './KnowledgeRows';
import type { OpenItem } from './useTopicSelection';
import { changeError, topicsOverviewQueryKey, useLinkChange } from './useTopicsOverview';

type OpenProps = { open: OpenItem | null; onOpen: (item: OpenItem) => void };

/** Renames a group or dissolves it; its entries stay. */
const GroupTools: React.FC<{ group: KnowledgeGroup }> = ({ group }) => {
  const [name, setName] = useState<string | null>(null);
  const change = useLinkChange(() => setName(null));
  return (
    <div className="space-y-2 px-2 pb-2">
      {name === null ? (
        <div className="flex flex-wrap gap-2">
          <Button type="button" size="sm" variant="ghost" aria-label={`Rename ${group.name}`} onClick={() => setName(group.name)}>
            Rename
          </Button>
          <Button type="button" size="sm" variant="ghost" aria-label={`Dissolve ${group.name}`} disabled={change.isPending} onClick={() => change.mutate({ do: 'dissolve-group', groupId: group.id })}>
            Dissolve
          </Button>
        </div>
      ) : (
        <form
          className="flex items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            change.mutate({ do: 'rename-group', groupId: group.id, name });
          }}
        >
          <Input aria-label={`New name of ${group.name}`} maxLength={60} value={name} onChange={(event) => setName(event.target.value)} autoFocus />
          <Button type="submit" size="sm" isLoading={change.isPending} disabled={name.trim() === ''}>
            Save
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setName(null)}>
            Cancel
          </Button>
        </form>
      )}
      {change.isError && (
        <p role="alert" className="text-sm text-red-500">
          {changeError(change.error)}
        </p>
      )}
    </div>
  );
};

/** Asks Janus to think again about the entries without a group. */
const SortAgain: React.FC = () => {
  const queryClient = useQueryClient();
  const ask = useMutation({
    mutationFn: async () => (await topicsOverviewApi.sortAgain()).data,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: topicsOverviewQueryKey }),
  });
  if (ask.data) {
    return (
      <p role="status" className="px-2 pb-2 text-sm text-gray-500 dark:text-gray-400">
        {ask.data.enabled
          ? 'I look at them with the next update of the pages, within the hour. I need at least 10 to suggest groups.'
          : 'Turn on Wiki synthesis in the text settings first; it makes the suggestions.'}
      </p>
    );
  }
  return (
    <div className="px-2 pb-2">
      <Button type="button" size="sm" variant="ghost" isLoading={ask.isPending} onClick={() => ask.mutate()}>
        Suggest groups for these
      </Button>
      {ask.isError && (
        <p role="alert" className="text-sm text-red-500">
          {changeError(ask.error)}
        </p>
      )}
    </div>
  );
};

type FoldProps = OpenProps & { label: string; note?: string; entries: OverviewKnowledge[]; children?: React.ReactNode };

/** One heading of the list; it starts unfolded when what is open stands under it. */
const Fold: React.FC<FoldProps> = ({ label, note, entries, children, open, onOpen }) => {
  const [chosen, setChosen] = useState<boolean | null>(null);
  const holdsOpen = open?.kind === 'entry' && entries.some((entry) => entry.id === open.id);
  const isUnfolded = chosen ?? holdsOpen;
  const Chevron = isUnfolded ? ChevronDown : ChevronRight;
  return (
    <section aria-label={label}>
      <button type="button" aria-expanded={isUnfolded} className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-800" onClick={() => setChosen(!isUnfolded)}>
        <Chevron size={14} className="shrink-0 text-gray-500" aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="block break-words font-medium">{label}</span>
          {note && <span className="block text-xs text-gray-500 dark:text-gray-400">{note}</span>}
        </span>
        <span className="text-gray-500 dark:text-gray-400">{entries.length}</span>
      </button>
      {isUnfolded && (
        <div className="ml-3 border-l border-gray-200 pl-2 dark:border-gray-700">
          <KnowledgeRows label={label} entries={entries} open={open} onOpen={onOpen} />
          {children}
        </div>
      )}
    </section>
  );
};

/** What is put away, folded below the list. */
export const PutAway: React.FC<OpenProps & { entries: OverviewKnowledge[] }> = ({ entries, ...shared }) =>
  entries.length > 0 ? <Fold label="Put away" note="the search still finds them" entries={entries} {...shared} /> : null;

/** The knowledge under its groups, then what has none. Entries come in the order given. */
export const GroupedKnowledge: React.FC<OpenProps & { groups: KnowledgeGroup[]; entries: OverviewKnowledge[] }> = ({ groups, entries, ...shared }) => {
  const rest = entries.filter((entry) => entry.group_id === null);
  return (
    <div>
      {groups.map((group) => (
        <Fold key={group.id} label={group.name} entries={entries.filter((entry) => entry.group_id === group.id)} {...shared}>
          <GroupTools group={group} />
        </Fold>
      ))}
      {rest.length > 0 && (
        <div className="mt-2 border-t border-gray-200 pt-2 dark:border-gray-700">
          <Fold label="Not in a group yet" entries={rest} {...shared}>
            <SortAgain />
          </Fold>
        </div>
      )}
    </div>
  );
};
