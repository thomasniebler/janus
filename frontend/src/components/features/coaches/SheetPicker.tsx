import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { coachesApi, type SheetColumns, type SheetPreview } from '../../../lib/coachesApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { formatServerDate } from '../../../lib/serverTime';
import { Button } from '../../ui/Button';
import { Input, Select } from '../../ui/Input';

interface SheetPickerProps {
  preview: SheetPreview | null;
  onChange: (preview: SheetPreview | null) => void;
}

const OPTIONAL = [
  ['actual', 'Write what was done into'],
  ['feedback', 'Write feedback into'],
  ['note', 'Read the focus of the week from'],
] as const;

const isLink = (text: string) => text.includes('/d/');

/** What was found in the sheet, and the columns the coach may use besides the days. */
const FoundPlan: React.FC<{ preview: SheetPreview; columns: SheetColumns; onChange: (preview: SheetPreview) => void }> = ({ preview, columns, onChange }) => {
  const taken = new Set([columns.week, ...columns.days]);
  const heading = (letter: string) => `${letter}: ${preview.labels[letter] ?? 'no heading'}`;
  return (
    <div className="space-y-3">
      <p className="text-sm">
        I found {preview.weeks} {preview.weeks === 1 ? 'week' : 'weeks'}. The week starts in column {heading(columns.week)}, the days are in{' '}
        {columns.days[0]} to {columns.days[6]}.
      </p>
      <div className="grid gap-4 sm:grid-cols-3">
        {OPTIONAL.map(([key, label]) => (
          <Select
            key={key}
            label={label}
            value={columns[key] ?? ''}
            onChange={(event) => onChange({ ...preview, columns: { ...columns, [key]: event.target.value || null } })}
          >
            <option value="">No column</option>
            {Object.keys(preview.labels)
              .filter((letter) => !taken.has(letter))
              .map((letter) => (
                <option key={letter} value={letter}>
                  {heading(letter)}
                </option>
              ))}
          </Select>
        ))}
      </div>
    </div>
  );
};

/** Find a Google Sheet by name or link, choose its tab, and confirm what the coach read from it. */
export const SheetPicker: React.FC<SheetPickerProps> = ({ preview, onChange }) => {
  const [text, setText] = useState('');
  const search = useMutation({ mutationFn: async (query: string) => (await coachesApi.searchSheets(query)).data });
  const open = useMutation({
    mutationFn: async ({ file, tab }: { file: string; tab?: string }) => (await coachesApi.previewSheet(file, tab)).data,
    onSuccess: onChange,
  });
  const error = open.error ?? search.error;

  const find = () => (isLink(text) ? open.mutate({ file: text.trim() }) : search.mutate(text.trim()));

  return (
    <div className="space-y-4">
      {preview ? (
        <div className="flex flex-wrap items-end gap-3">
          <p className="min-w-0 flex-1 basis-48 break-words font-semibold">{preview.title}</p>
          <div className="w-full max-w-56">
            <Select label="Tab" value={preview.tab ?? ''} disabled={open.isPending} onChange={(event) => open.mutate({ file: preview.id, tab: event.target.value })}>
              {preview.tabs.map((tab) => (
                <option key={tab} value={tab}>
                  {tab}
                </option>
              ))}
            </Select>
          </div>
          <Button type="button" variant="ghost" onClick={() => onChange(null)}>
            Other sheet
          </Button>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-0 flex-1 basis-64">
              <Input
                label="Name or link of the sheet"
                value={text}
                onChange={(event) => setText(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key !== 'Enter') return;
                  event.preventDefault();
                  find();
                }}
              />
            </div>
            <Button type="button" onClick={find} isLoading={search.isPending || open.isPending}>
              {text.trim() ? 'Find' : 'Show my latest'}
            </Button>
          </div>
          {search.data &&
            (search.data.length > 0 ? (
              <ul aria-label="Your sheets" className="divide-y divide-gray-200 dark:divide-gray-700">
                {search.data.map((file) => (
                  <li key={file.id}>
                    <button
                      type="button"
                      disabled={open.isPending}
                      onClick={() => open.mutate({ file: file.id })}
                      className="flex min-h-11 w-full flex-wrap items-center justify-between gap-x-3 py-1.5 text-left hover:underline"
                    >
                      <span className="min-w-0 break-words font-semibold">{file.name}</span>
                      <span className="text-sm text-gray-500 dark:text-gray-400">{formatServerDate(file.modified_at, { dateStyle: 'medium' })}</span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm">No sheet found.</p>
            ))}
        </>
      )}
      {preview?.columns && <FoundPlan preview={preview} columns={preview.columns} onChange={onChange} />}
      {preview?.error && <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">{preview.error}</p>}
      {error && (
        <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">
          {requestErrorMessage(error, 'The sheet could not be read.')}
        </p>
      )}
    </div>
  );
};
