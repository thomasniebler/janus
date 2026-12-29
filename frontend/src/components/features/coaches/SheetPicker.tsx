import React, { useState } from 'react';
import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient, type UseQueryResult } from '@tanstack/react-query';
import { Check, FileSpreadsheet } from 'lucide-react';
import { useDebouncedValue } from '../../../hooks/useDebouncedValue';
import { coachesApi, type SheetColumns, type SheetFile, type SheetPreview } from '../../../lib/coachesApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { formatServerDate } from '../../../lib/serverTime';
import { Button } from '../../ui/Button';
import { Input, Select } from '../../ui/Input';
import { amount } from './coachText';
import { FoldedFields } from './FoldedFields';

interface SheetPickerProps {
  preview: SheetPreview | null;
  onChange: (preview: SheetPreview | null) => void;
}

const OPTIONAL = [
  ['actual', 'Write what was done into'],
  ['feedback', 'Write feedback into'],
  ['note', 'Read the focus of the week from'],
] as const;

/** How many sheets are listed, and how many of them are looked into; Google counts requests per minute. */
const SHOWN = 8;
const CHECKED = 5;

const isLink = (text: string) => text.includes('/d/');
const dateText = (day: string | null) => formatServerDate(day, { dateStyle: 'medium' });
const errorClass = 'text-sm font-medium text-red-600 dark:text-red-400';
const mutedClass = 'text-sm text-gray-500 dark:text-gray-400 uiv4:text-v4-ink-muted';

const previewQuery = (file: string, tab?: string) => ({
  queryKey: ['coach-sheet', file, tab ?? null],
  queryFn: async () => (await coachesApi.previewSheet(file, tab)).data,
  staleTime: 5 * 60_000,
  retry: false,
});

/** What was found in the sheet, with one week to recognise the plan by; the other columns can be changed. */
const FoundPlan: React.FC<{ preview: SheetPreview; columns: SheetColumns; onChange: (preview: SheetPreview) => void }> = ({ preview, columns, onChange }) => {
  const taken = new Set([columns.week, ...columns.days]);
  const heading = (letter: string) => `${letter}: ${preview.labels[letter] ?? 'no heading'}`;
  const written = [columns.actual, columns.feedback].flatMap((letter) => (letter ? [preview.labels[letter] ?? letter] : []));
  return (
    <div className="space-y-3">
      <p className="text-sm">
        I found {preview.weeks} {preview.weeks === 1 ? 'week' : 'weeks'}
        {preview.last_week && `, up to the week of ${dateText(preview.last_week)}`}.{' '}
        {written.length > 0 ? `I will write your reports into ${written.map((label) => `“${label}”`).join(' and ')}.` : 'I will not write your reports into the sheet.'}
      </p>
      {preview.sample.length > 0 && (
        <ul aria-label="One week of your plan" className="flex flex-wrap gap-2">
          {preview.sample.map(({ day, amount: planned }) => (
            <li key={day} className="rounded-lg bg-gray-100 px-3 py-1.5 text-sm dark:bg-gray-800 uiv2:rounded-none uiv4:bg-v4-surface-strong">
              {formatServerDate(day, { weekday: 'short' })} <strong>{amount(planned)}</strong>
            </li>
          ))}
        </ul>
      )}
      <FoldedFields label="Change the columns">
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
      </FoldedFields>
    </div>
  );
};

/** Whether a sheet of the list holds a plan; nothing when it was not looked into. */
const PlanHint: React.FC<{ check: UseQueryResult<SheetPreview> | undefined }> = ({ check }) => {
  if (check?.isLoading) return <span className={mutedClass}>Looking for a plan …</span>;
  if (!check?.data) return null;
  if (!check.data.columns) return <span className={mutedClass}>No weekly plan found</span>;
  return (
    <span className="inline-flex items-center gap-1 text-sm font-semibold text-green-700 dark:text-green-400">
      <Check size={14} aria-hidden /> Plan found: {check.data.weeks} {check.data.weeks === 1 ? 'week' : 'weeks'}
    </span>
  );
};

const SheetList: React.FC<{ files: SheetFile[]; isBusy: boolean; onPick: (file: string) => void }> = ({ files, isBusy, onPick }) => {
  const checks = useQueries({ queries: files.slice(0, CHECKED).map((file) => previewQuery(file.id)) });
  return (
    <ul aria-label="Your sheets" className="divide-y divide-gray-200 dark:divide-gray-700">
      {files.map((file, index) => (
        <li key={file.id}>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => onPick(file.id)}
            className="flex min-h-14 w-full items-center gap-3 py-2 text-left hover:underline disabled:opacity-60"
          >
            <FileSpreadsheet size={20} aria-hidden className="shrink-0" />
            <span className="min-w-0 flex-1">
              <span className="block break-words font-semibold">{file.name}</span>
              <PlanHint check={checks[index]} />
            </span>
            <span className={`shrink-0 ${mutedClass}`}>{dateText(file.modified_at)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
};

/** The latest sheets at once, narrowed while typing; a pasted link is opened directly. */
const SheetSearch: React.FC<{ isOpening: boolean; onPick: (file: string) => void }> = ({ isOpening, onPick }) => {
  const [text, setText] = useState('');
  const query = useDebouncedValue(text.trim(), 400);
  const link = isLink(text) ? text.trim() : null;
  const search = useQuery({
    queryKey: ['coach-sheets', query],
    queryFn: async () => (await coachesApi.searchSheets(query)).data,
    enabled: !isLink(query),
    placeholderData: keepPreviousData,
    retry: false,
  });
  const files = (search.data ?? []).slice(0, SHOWN);

  return (
    <div className="space-y-3">
      <Input
        label="Choose your sheet"
        help={
          <>
            <p>These are your latest Google Sheets. Type a part of the name to find an older one, or paste its link.</p>
            <p>A plan has one row per week, a column with the first day of the week, and one column for each weekday.</p>
          </>
        }
        type="search"
        placeholder="Search by name, or paste a link"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key !== 'Enter') return;
          event.preventDefault();
          if (link) onPick(link);
        }}
      />
      {link && (
        <Button type="button" onClick={() => onPick(link)} isLoading={isOpening}>
          Open this link
        </Button>
      )}
      {!link && search.isLoading && <p role="status" className={mutedClass}>Loading your sheets …</p>}
      {!link && files.length > 0 && <SheetList files={files} isBusy={isOpening} onPick={onPick} />}
      {!link && search.data?.length === 0 && (
        <p className="text-sm">{query ? `No sheet found for “${query}”.` : 'There is no Google Sheet in your Drive yet.'}</p>
      )}
      {!link && search.error && <p role="alert" className={errorClass}>{requestErrorMessage(search.error, 'Your sheets could not be loaded.')}</p>}
    </div>
  );
};

/** Pick a Google Sheet from the latest ones, choose its tab, and confirm what the coach read from it. */
export const SheetPicker: React.FC<SheetPickerProps> = ({ preview, onChange }) => {
  const queryClient = useQueryClient();
  const open = useMutation({
    mutationFn: ({ file, tab }: { file: string; tab?: string }) => queryClient.fetchQuery(previewQuery(file, tab)),
    onSuccess: onChange,
  });

  return (
    <div className="space-y-4">
      {preview ? (
        <div className="flex flex-wrap items-end gap-3">
          <p className="min-w-0 flex-1 basis-48 break-words font-semibold">{preview.title}</p>
          {preview.tabs.length > 1 && (
            <div className="w-full max-w-56">
              <Select label="Tab" value={preview.tab ?? ''} disabled={open.isPending} onChange={(event) => open.mutate({ file: preview.id, tab: event.target.value })}>
                {preview.tabs.map((tab) => (
                  <option key={tab} value={tab}>
                    {tab}
                  </option>
                ))}
              </Select>
            </div>
          )}
          <Button type="button" variant="ghost" onClick={() => onChange(null)}>
            Other sheet
          </Button>
        </div>
      ) : (
        <SheetSearch isOpening={open.isPending} onPick={(file) => open.mutate({ file })} />
      )}
      {preview?.columns && <FoundPlan preview={preview} columns={preview.columns} onChange={onChange} />}
      {preview?.error && <p role="alert" className={errorClass}>{preview.error}</p>}
      {open.error && <p role="alert" className={errorClass}>{requestErrorMessage(open.error, 'The sheet could not be read.')}</p>}
    </div>
  );
};
