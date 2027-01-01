import React, { useState } from 'react';
import { ArrowLeft, X } from 'lucide-react';

import { kindLabel, type GroupDecision, type GroupSuggestion, type TopicsOverview } from '../../../lib/topicsOverview';
import { Button } from '../../ui/Button';
import { Input } from '../../ui/Input';
import { changeError, useLinkChange } from './useTopicsOverview';

const SHOWN_CHIPS = 6;
const MUTED = 'text-xs text-gray-500 dark:text-gray-400';

/** What the user changed about a suggestion before answering it. */
type Draft = { name?: string; without: number[] };
const UNTOUCHED: Draft = { without: [] };

const accepted = (suggestion: GroupSuggestion, draft: Draft): GroupDecision => {
  const entryIds = suggestion.entry_ids.filter((id) => !draft.without.includes(id));
  return { id: suggestion.id, accept: entryIds.length > 0, name: draft.name?.trim() || suggestion.name, entry_ids: entryIds };
};

type Entries = Map<number, { title: string; kind: string }>;

/** The entries of a suggestion, each of which can be left out. */
const Chips: React.FC<{ ids: number[]; entries: Entries; onLeaveOut: (id: number) => void }> = ({ ids, entries, onLeaveOut }) => {
  const [all, setAll] = useState(false);
  const shown = all ? ids : ids.slice(0, SHOWN_CHIPS);
  return (
    <ul className="flex flex-wrap items-center gap-2" aria-label="Entries">
      {shown.map((id) => {
        const entry = entries.get(id);
        return (
          <li key={id} className="inline-flex max-w-full items-center gap-2 rounded-lg border border-gray-200 px-2 py-1 text-sm dark:border-gray-700">
            <span className="min-w-0 break-words">{entry?.title}</span>
            <span className={MUTED}>{entry?.kind}</span>
            <button type="button" aria-label={`Leave out ${entry?.title}`} className="p-0.5 text-gray-500 hover:text-red-500" onClick={() => onLeaveOut(id)}>
              <X size={12} aria-hidden />
            </button>
          </li>
        );
      })}
      {ids.length > shown.length && (
        <li>
          <button type="button" className="text-sm text-primary hover:underline" onClick={() => setAll(true)}>
            {ids.length - shown.length} more
          </button>
        </li>
      )}
    </ul>
  );
};

type SuggestionProps = {
  suggestion: GroupSuggestion;
  draft: Draft;
  onDraft: (draft: Draft) => void;
  entries: Entries;
  /** The name is one of the groups already there. */
  isExisting: boolean;
  disabled: boolean;
  onAnswer: (decision: GroupDecision) => void;
};

const Suggestion: React.FC<SuggestionProps> = ({ suggestion, draft, onDraft, entries, isExisting, disabled, onAnswer }) => {
  const isGroup = suggestion.kind === 'group';
  const decision = accepted(suggestion, draft);
  const ids = decision.entry_ids ?? [];
  const name = draft.name ?? suggestion.name ?? '';
  return (
    <li
      aria-label={isGroup ? (suggestion.name ?? '') : 'Put away'}
      className={`space-y-3 rounded-xl border p-3 ${isGroup ? 'border-gray-200 dark:border-gray-700' : 'border-dashed border-gray-300 dark:border-gray-600'}`}
    >
      {isGroup ? (
        <div className="space-y-1">
          <Input aria-label={`Name of ${suggestion.name}`} maxLength={60} value={name} onChange={(event) => onDraft({ ...draft, name: event.target.value })} />
          {isExisting && <p className={MUTED}>You have this group. These would join it.</p>}
        </div>
      ) : (
        <div className="space-y-1">
          <h4 className="font-semibold">Put away {ids.length === 1 ? '1 entry' : `${ids.length} entries`}</h4>
          <p className={MUTED}>Only came up in passing. No text and not in the list; the search still finds them.</p>
        </div>
      )}
      <Chips ids={ids} entries={entries} onLeaveOut={(id) => onDraft({ ...draft, without: [...draft.without, id] })} />
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" disabled={disabled || !decision.accept} onClick={() => onAnswer(decision)}>
          {isGroup ? 'Use this group' : 'Put away'}
        </Button>
        <Button type="button" size="sm" variant="outline" disabled={disabled} onClick={() => onAnswer({ id: suggestion.id, accept: false })}>
          {isGroup ? 'No' : 'Keep them'}
        </Button>
      </div>
    </li>
  );
};

/** The groups Janus suggests for the knowledge; each can be renamed, thinned out, used or refused. */
export const GroupReview: React.FC<{ overview: TopicsOverview; onLeave: () => void }> = ({ overview, onLeave }) => {
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const change = useLinkChange();
  const suggestions = overview.group_suggestions;
  const groups = suggestions.filter((row) => row.kind === 'group');
  const entries: Entries = new Map(
    overview.knowledge.flatMap((row) => (row.id === null ? [] : [[row.id, { title: row.title, kind: kindLabel(row.type) }] as const]))
  );
  const names = new Set(overview.groups.map((group) => group.name));
  const answer = (decisions: GroupDecision[]) => change.mutate({ do: 'decide', decisions });
  const draftOf = (row: GroupSuggestion) => drafts[row.id] ?? UNTOUCHED;
  return (
    <div className="space-y-3">
      <Button type="button" variant="ghost" size="sm" onClick={onLeave} icon={<ArrowLeft size={14} />}>
        All knowledge
      </Button>
      {suggestions.length === 0 && (
        <p role="status" className="px-2 text-sm text-gray-500 dark:text-gray-400">
          Everything is answered.
        </p>
      )}
      {groups.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">{groups.length === 1 ? '1 group suggested' : `${groups.length} groups suggested`}</h3>
          {groups.length > 1 && (
            <Button type="button" size="sm" variant="outline" disabled={change.isPending} onClick={() => answer(groups.map((row) => accepted(row, draftOf(row))))}>
              Use all groups
            </Button>
          )}
        </div>
      )}
      {change.isError && (
        <p role="alert" className="text-sm text-red-500">
          {changeError(change.error)}
        </p>
      )}
      <ul className="grid items-start gap-3 @3xl:grid-cols-2">
        {suggestions.map((row) => (
          <Suggestion
            key={row.id}
            suggestion={row}
            draft={draftOf(row)}
            onDraft={(draft) => setDrafts((previous) => ({ ...previous, [row.id]: draft }))}
            entries={entries}
            isExisting={row.name !== null && names.has(row.name)}
            disabled={change.isPending}
            onAnswer={(decision) => answer([decision])}
          />
        ))}
      </ul>
    </div>
  );
};
