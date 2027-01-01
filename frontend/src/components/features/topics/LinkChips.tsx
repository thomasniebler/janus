import React, { useState } from 'react';
import { Link2, Plus, X } from 'lucide-react';

import { Input } from '../../ui/Input';

/** Something that is linked, or could be. */
export type Linkable = { key: string; title: string; kind: string; note?: string };

const MAX_OFFERED = 8;
const MUTED = 'text-xs text-gray-500 dark:text-gray-400';
const ROW = 'flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-800';

type PickerProps = {
  label: string;
  options: Linkable[];
  onPick: (key: string) => void;
  /** Offers to make what was typed, when nothing has that name. */
  onCreate?: (name: string) => void;
  /** What `onCreate` makes. */
  createLabel?: string;
  disabled?: boolean;
};

/** Finds something by name to link it. */
const LinkPicker: React.FC<PickerProps> = ({ label, options, onPick, onCreate, createLabel = 'New concept', disabled }) => {
  const [query, setQuery] = useState('');
  const typed = query.trim();
  const found = options.filter((option) => option.title.toLowerCase().includes(typed.toLowerCase()));
  const isNew = typed !== '' && !options.some((option) => option.title.toLowerCase() === typed.toLowerCase());
  return (
    <div className="max-w-md space-y-1 rounded-xl border border-gray-200 p-2 dark:border-gray-700">
      <Input aria-label={label} placeholder="Type a name" value={query} onChange={(event) => setQuery(event.target.value)} autoFocus />
      <ul aria-label="Matches">
        {found.slice(0, MAX_OFFERED).map((option) => (
          <li key={option.key}>
            <button type="button" className={ROW} disabled={disabled} onClick={() => onPick(option.key)}>
              <Link2 size={14} className="shrink-0 text-primary" aria-hidden />
              <span className="min-w-0 flex-1">
                <span className="block break-words">{option.title}</span>
                {option.note && <span className={`block ${MUTED}`}>{option.note}</span>}
              </span>
              <span className={MUTED}>{option.kind}</span>
            </button>
          </li>
        ))}
      </ul>
      {found.length > MAX_OFFERED && <p className={`px-2 ${MUTED}`}>{found.length - MAX_OFFERED} more, type to narrow down</p>}
      {found.length === 0 && !(onCreate && isNew) && <p className={`px-2 ${MUTED}`}>Nothing has this name.</p>}
      {onCreate && isNew && (
        <button type="button" className={`${ROW} text-primary`} disabled={disabled} onClick={() => onCreate(typed)}>
          <Plus size={14} aria-hidden /> {createLabel} “{typed}”
        </button>
      )}
    </div>
  );
};

type LinkChipsProps = Omit<PickerProps, 'label'> & {
  title: string;
  linked: Linkable[];
  empty: string;
  addLabel: string;
  /** Left out for something without a page. */
  onOpen?: (key: string) => void;
  onRemove: (key: string) => void;
  error?: string | null;
  children?: React.ReactNode;
};

/** What is linked, each with a way to open it and to take it out, and a search to link more. */
export const LinkChips: React.FC<LinkChipsProps> = ({ title, linked, empty, addLabel, onOpen, onRemove, error, children, options, onPick, onCreate, createLabel, disabled }) => {
  const [adding, setAdding] = useState(false);
  return (
    <section aria-label={title} className="space-y-2">
      <h3 className="text-sm font-semibold">{title}</h3>
      {linked.length === 0 && <p className="text-sm text-gray-500 dark:text-gray-400">{empty}</p>}
      <ul aria-label={title} className="flex flex-wrap items-center gap-2">
        {linked.map(({ key, title: name, kind }) => (
          <li key={key} className="inline-flex max-w-full items-center gap-2 rounded-lg border border-gray-200 px-2 py-1 text-sm dark:border-gray-700">
            {onOpen ? (
              <button type="button" className="min-w-0 break-words text-left hover:text-primary" onClick={() => onOpen(key)}>
                {name} <span className={`ml-1 ${MUTED}`}>{kind}</span>
              </button>
            ) : (
              <span className="min-w-0 break-words">{name}</span>
            )}
            <button type="button" aria-label={`Take out ${name}`} disabled={disabled} className="shrink-0 p-1 text-gray-500 hover:text-red-500" onClick={() => onRemove(key)}>
              <X size={12} aria-hidden />
            </button>
          </li>
        ))}
        <li>
          <button
            type="button"
            aria-expanded={adding}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-sm text-primary"
            onClick={() => setAdding((value) => !value)}
          >
            {adding ? <X size={14} aria-hidden /> : <Plus size={14} aria-hidden />} {adding ? 'Close' : addLabel}
          </button>
        </li>
      </ul>
      {adding && <LinkPicker label={addLabel} options={options} onPick={onPick} onCreate={onCreate} createLabel={createLabel} disabled={disabled} />}
      {error && (
        <p role="alert" className="text-sm text-red-500">
          {error}
        </p>
      )}
      {children}
    </section>
  );
};
