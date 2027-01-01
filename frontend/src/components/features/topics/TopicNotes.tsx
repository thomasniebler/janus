import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Pencil, Plus, Trash2 } from 'lucide-react';

import { formatServerDate } from '../../../lib/serverTime';
import { topicNotesApi, topicNotesQueryKey, type TopicNote } from '../../../lib/topicNotesApi';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { Input } from '../../ui/Input';

/** The longest note the server keeps. */
const MAX_NOTE = 1000;

const NoteEditor: React.FC<{ note: TopicNote; isSaving: boolean; onSave: (text: string) => void; onCancel: () => void }> = ({ note, isSaving, onSave, onCancel }) => {
  const [text, setText] = useState(note.text);
  return (
    <form
      className="space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (text.trim()) onSave(text.trim());
      }}
    >
      <textarea
        aria-label="Change note"
        value={text}
        maxLength={MAX_NOTE}
        rows={2}
        onChange={(event) => setText(event.target.value)}
        className="w-full resize-y rounded-xl border border-gray-200 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 dark:border-gray-700 dark:bg-gray-900"
      />
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" size="sm" isLoading={isSaving} disabled={!text.trim()}>
          Save
        </Button>
      </div>
    </form>
  );
};

const NotesCard: React.FC<{ topicId: number }> = ({ topicId }) => {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState('');
  const [editing, setEditing] = useState<number | null>(null);
  const onSettled = () => queryClient.invalidateQueries({ queryKey: topicNotesQueryKey(topicId) });
  const notes = useQuery({ queryKey: topicNotesQueryKey(topicId), queryFn: async () => (await topicNotesApi.list(topicId)).data });
  const add = useMutation({ mutationFn: (text: string) => topicNotesApi.add(topicId, text), onSuccess: () => setDraft(''), onSettled });
  const edit = useMutation({
    mutationFn: ({ id, text }: { id: number; text: string }) => topicNotesApi.edit(topicId, id, text),
    onSuccess: () => setEditing(null),
    onSettled,
  });
  const remove = useMutation({ mutationFn: (id: number) => topicNotesApi.delete(topicId, id), onSettled });
  const rows = notes.data ?? [];
  return (
    <Card className="space-y-3 p-4 md:p-5" data-testid="topic-notes">
      <div>
        <h3 className="text-base font-bold">
          Notes <span className="ml-1 text-sm font-medium text-gray-500 dark:text-gray-400">{rows.length}</span>
        </h3>
        <p className="text-sm text-gray-500 dark:text-gray-400">What matters for this topic only. Janus keeps it in mind here, not everywhere.</p>
      </div>
      {rows.length > 0 && (
        <ul aria-label="Notes" className="space-y-2">
          {rows.map((note) => (
            <li key={note.id} className="rounded-2xl border border-gray-100 bg-white/60 px-3 py-2 dark:border-gray-800 dark:bg-gray-900/40">
              {editing === note.id ? (
                <NoteEditor note={note} isSaving={edit.isPending} onSave={(text) => edit.mutate({ id: note.id, text })} onCancel={() => setEditing(null)} />
              ) : (
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="whitespace-pre-wrap break-words text-sm">{note.text}</p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      {note.by_user ? 'You' : 'Janus'}, {formatServerDate(note.updated_at)}
                    </p>
                  </div>
                  <Button type="button" variant="ghost" size="sm" aria-label={`Change note: ${note.text}`} onClick={() => setEditing(note.id)} icon={<Pencil size={14} />} />
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-label={`Delete note: ${note.text}`}
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(note.id)}
                    icon={<Trash2 size={14} className="text-red-500" />}
                  />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (draft.trim() && !add.isPending) add.mutate(draft.trim());
        }}
      >
        <div className="min-w-0 flex-1">
          <Input aria-label="New note" placeholder="New note" maxLength={MAX_NOTE} value={draft} onChange={(event) => setDraft(event.target.value)} />
        </div>
        <Button type="submit" variant="outline" isLoading={add.isPending} disabled={!draft.trim()} icon={<Plus size={16} />}>
          Add
        </Button>
      </form>
      {notes.isError && (
        <p role="alert" className="text-sm text-red-500">
          The notes could not be loaded. Try again in a moment.
        </p>
      )}
      {(add.isError || edit.isError || remove.isError) && (
        <p role="alert" className="text-sm text-red-500">
          The note could not be saved. Try again.
        </p>
      )}
    </Card>
  );
};

/** What matters for this topic only: Janus notes it from chats, and the user can add, change and delete notes. A group has none. */
export const TopicNotes: React.FC<{ topicId: number; isGroup?: boolean }> = ({ topicId, isGroup }) => (isGroup ? null : <NotesCard topicId={topicId} />);
