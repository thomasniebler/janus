import React, { useMemo, useState } from 'react';
import axios from 'axios';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { FolderPlus } from 'lucide-react';
import { wikiApi } from '../../api';
import type { WikiPageSummary } from '../../types';
import { Button } from '../ui/Button';
import { Input } from '../ui/Input';
import { parseMarkerKeywords } from './topics/topicWords';

type WikiGroupFormProps = {
  pages: WikiPageSummary[];
  onCreated: (pageId: number) => void;
  onCancel: () => void;
};

const errorMessage = (error: unknown) =>
  axios.isAxiosError(error) ? (error.response?.data?.detail ?? error.message) : 'Creating the group failed.';

/**
 * Gathers pages under a new group page, such as "ETO Explorer" above the pages about its parts. The group is a
 * topic of its own that also takes the mail its marker keywords match, if it has any; Janus writes its page as an overview of the pages under it.
 */
export const WikiGroupForm: React.FC<WikiGroupFormProps> = ({ pages, onCreated, onCancel }) => {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState('');
  const [markerKeywords, setMarkerKeywords] = useState('');
  const [filter, setFilter] = useState('');
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const shown = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return [...pages]
      .filter((page) => !needle || page.title.toLowerCase().includes(needle) || selected.has(page.id))
      .sort((a, b) => a.title.localeCompare(b.title));
  }, [pages, filter, selected]);
  const create = useMutation({
    mutationFn: () => wikiApi.createGroup(title.trim(), [...selected], parseMarkerKeywords(markerKeywords)),
    onSuccess: (response) => {
      queryClient.invalidateQueries({ queryKey: ['wiki-pages'] });
      queryClient.invalidateQueries({ queryKey: ['wiki-page'] });
      queryClient.invalidateQueries({ queryKey: ['topics'] });
      onCreated(response.data.id);
    },
  });
  const toggle = (id: number) =>
    setSelected((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <form
      className="space-y-3 rounded-2xl border border-gray-200 dark:border-gray-700 p-3"
      aria-label="New group"
      onSubmit={(event) => {
        event.preventDefault();
        create.mutate();
      }}
    >
      <Input label="Group title" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="ETO Explorer" />
      <Input
        label="Marker keywords (optional)"
        value={markerKeywords}
        onChange={(event) => setMarkerKeywords(event.target.value)}
        placeholder="Comma-separated words, senders, or phrases"
      />
      <p className="text-xs text-gray-500 dark:text-gray-400">New mail that contains one of them goes to this group.</p>
      {pages.length > 0 && (
        <>
          <Input label="Find pages to add" value={filter} onChange={(event) => setFilter(event.target.value)} />
          <fieldset className="max-h-64 overflow-y-auto space-y-1">
            <legend className="sr-only">Pages to file under the group</legend>
            {shown.map((page) => (
              <label key={page.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={selected.has(page.id)} onChange={() => toggle(page.id)} />
                <span className="truncate">{page.title}</span>
              </label>
            ))}
            {shown.length === 0 && <p className="text-sm text-gray-500 dark:text-gray-400">No pages match.</p>}
          </fieldset>
        </>
      )}
      {create.isError && (
        <p className="text-sm text-red-600 dark:text-red-400" role="alert">
          {errorMessage(create.error)}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" icon={<FolderPlus size={16} />} isLoading={create.isPending} disabled={!title.trim()}>
          Create group{selected.size ? ` with ${selected.size} page${selected.size === 1 ? '' : 's'}` : ''}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
};
