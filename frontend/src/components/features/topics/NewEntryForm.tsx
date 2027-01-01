import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus } from 'lucide-react';

import { topicApi, wikiApi } from '../../../api';
import { topicsOverviewApi } from '../../../lib/topicsOverview';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { parseMarkerKeywords, type NewEntryDraft } from './topicWords';
import type { OpenItem } from './useTopicSelection';
import { changeError } from './useTopicsOverview';

type Kind = 'topic' | 'group' | 'concept';

const KINDS: { id: Kind; label: string; hint: string; field: string; placeholder: string }[] = [
  { id: 'topic', label: 'Topic', hint: 'Something going on, such as a move or a trip.', field: 'Manual topic title', placeholder: 'e.g. Home blog' },
  { id: 'group', label: 'Group', hint: 'Only gathers other topics and the mail about them.', field: 'Group title', placeholder: 'e.g. House' },
  { id: 'concept', label: 'Concept', hint: 'Knowledge that stays and can belong to several topics.', field: 'Concept name', placeholder: 'e.g. Heat pump' },
];

const create = async (kind: Kind, draft: NewEntryDraft): Promise<OpenItem> => {
  const title = draft.title.trim();
  const keywords = parseMarkerKeywords(draft.marker_keywords);
  if (kind === 'concept') return { kind: 'entry', id: (await topicsOverviewApi.createConcept(title)).data.id };
  if (kind === 'group') {
    const page = (await wikiApi.createGroup(title, [], keywords)).data;
    return page.subject_id ? { kind: 'topic', id: page.subject_id } : { kind: 'page', id: page.id };
  }
  return { kind: 'topic', id: (await topicApi.create({ title, summary: draft.summary.trim(), marker_keywords: keywords })).data.id };
};

const isComplete = (kind: Kind, { title, summary, marker_keywords }: NewEntryDraft) =>
  title.trim() !== '' && (kind !== 'topic' || (summary.trim() !== '' && parseMarkerKeywords(marker_keywords).length > 0));

type NewEntryFormProps = {
  draft: NewEntryDraft;
  onDraft: (draft: NewEntryDraft) => void;
  onCreated: (item: OpenItem) => void;
  onCancel: () => void;
};

/** Adds a topic, a group of topics or a concept. */
export const NewEntryForm: React.FC<NewEntryFormProps> = ({ draft, onDraft, onCreated, onCancel }) => {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<Kind>('topic');
  const { label, hint, field, placeholder } = KINDS.find(({ id }) => id === kind) ?? KINDS[0];
  const save = useMutation({
    mutationFn: () => create(kind, draft),
    onSuccess: async (item) => {
      await Promise.all([['topics'], ['dashboard'], ['wiki-pages']].map((queryKey) => queryClient.invalidateQueries({ queryKey })));
      onCreated(item);
    },
  });
  return (
    <Card className="p-4 md:p-5">
      <form
        aria-label="New"
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        <fieldset className="space-y-1">
          <legend className="sr-only">What to add</legend>
          <div className="flex flex-wrap gap-4 text-sm">
            {KINDS.map(({ id, label: name }) => (
              <label key={id} className="flex items-center gap-2">
                <input type="radio" name="new-entry-kind" checked={kind === id} onChange={() => setKind(id)} /> {name}
              </label>
            ))}
          </div>
          <p className="text-xs text-gray-500 dark:text-gray-400">{hint}</p>
        </fieldset>
        <Input
          label={kind === 'concept' ? 'Name' : 'Title'}
          aria-label={field}
          value={draft.title}
          maxLength={200}
          onChange={(event) => onDraft({ ...draft, title: event.target.value })}
          placeholder={placeholder}
        />
        {kind === 'topic' && (
          <div className="space-y-1">
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">Description</label>
            <textarea
              aria-label="Manual topic description"
              value={draft.summary}
              onChange={(event) => onDraft({ ...draft, summary: event.target.value })}
              rows={3}
              placeholder="Summarize what kind of mail belongs to this topic."
              className="w-full resize-y rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 dark:border-gray-700 dark:bg-gray-900"
            />
          </div>
        )}
        {kind !== 'concept' && (
          <div className="space-y-1">
            <Input
              label={kind === 'group' ? 'Marker keywords (optional)' : 'Marker keywords'}
              aria-label={kind === 'group' ? 'Group marker keywords' : 'Manual topic marker keywords'}
              value={draft.marker_keywords}
              onChange={(event) => onDraft({ ...draft, marker_keywords: event.target.value })}
              placeholder="Comma-separated keywords, senders, or phrases"
            />
            <p className="text-xs text-gray-500 dark:text-gray-400">Mail that contains one of these words belongs to it.</p>
          </div>
        )}
        {save.isError && (
          <p role="alert" className="text-sm text-red-500">
            {changeError(save.error)}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
          <Button type="submit" isLoading={save.isPending} disabled={!isComplete(kind, draft)} icon={<Plus size={16} />}>
            Save {label.toLowerCase()}
          </Button>
        </div>
      </form>
    </Card>
  );
};
