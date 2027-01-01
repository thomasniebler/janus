import React, { useEffect, useId, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Search } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import { searchApi } from '../../../lib/searchApi';
import { useNavItems } from '../../layout/useNavItems';
import { Modal } from '../../ui/Modal';
import { onOpenSearch } from './openSearch';
import { hitEntries, matchingPages, pageEntries, type SearchEntry } from './searchEntries';

const MIN_LETTERS = 2;
const WAIT_MS = 200;

/** `value`, once it has stayed the same for `WAIT_MS`: the server is asked when the typing pauses. */
const useSettled = (value: string): string => {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), WAIT_MS);
    return () => window.clearTimeout(timer);
  }, [value]);
  return settled;
};

interface ResultsProps {
  entries: SearchEntry[];
  active: number;
  listId: string;
  onPick: (entry: SearchEntry) => void;
  onPoint: (index: number) => void;
}

const Results: React.FC<ResultsProps> = ({ entries, active, listId, onPick, onPoint }) => (
  <ul id={listId} role="listbox" aria-label="Results" className="max-h-[50vh] overflow-y-auto">
    {entries.map((entry, index) => (
      <li
        key={entry.key}
        id={`${listId}-${index}`}
        role="option"
        aria-selected={index === active}
        onMouseEnter={() => onPoint(index)}
        onClick={() => onPick(entry)}
        className="cursor-pointer rounded-lg px-3 py-2 aria-selected:bg-gray-500/10"
      >
        <span className="flex items-baseline gap-3">
          <span className="min-w-0 flex-1 truncate text-[15px] font-semibold">{entry.title}</span>
          <span className="shrink-0 text-[13px] text-gray-500 dark:text-gray-400">{entry.detail}</span>
        </span>
        {entry.snippet && <span className="block truncate text-[13px] text-gray-600 dark:text-gray-300">{entry.snippet}</span>}
      </li>
    ))}
  </ul>
);

/** The field itself, mounted only while it is open so every opening starts empty. */
const SearchField: React.FC<{ onClose: () => void }> = ({ onClose }) => {
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const navItems = useNavItems();
  const listId = useId();
  const settled = useSettled(query.trim());
  const asks = settled.length >= MIN_LETTERS;
  const found = useQuery({ queryKey: ['search', settled], queryFn: async () => (await searchApi.search(settled)).data, enabled: asks });
  const pages = useMemo(() => matchingPages(pageEntries(navItems), query), [navItems, query]);
  const entries = useMemo(() => [...pages, ...hitEntries(asks ? (found.data?.hits ?? []) : [])], [pages, asks, found.data]);
  const shown = Math.min(active, Math.max(entries.length - 1, 0));
  const missing = asks ? (found.data?.not_searched ?? []) : [];

  const pick = (entry: SearchEntry | undefined) => {
    if (!entry) return;
    onClose();
    navigate(entry.path);
  };
  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      setActive(entries.length === 0 ? 0 : (shown + step + entries.length) % entries.length);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      pick(entries[shown]);
    }
  };

  return (
    <div className="p-3">
      <label className="flex items-center gap-2 rounded-xl border border-gray-200 px-3 dark:border-gray-700">
        <Search size={18} aria-hidden="true" className="shrink-0 text-gray-400" />
        <input
          autoFocus
          type="search"
          role="combobox"
          aria-label="Search Janus"
          aria-expanded={entries.length > 0}
          aria-controls={listId}
          aria-activedescendant={entries.length > 0 ? `${listId}-${shown}` : undefined}
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
          placeholder="Mail, tasks, topics, pages"
          className="min-h-11 w-full bg-transparent text-base outline-none"
        />
      </label>
      <div className="mt-2" aria-live="polite">
        <Results entries={entries} active={shown} listId={listId} onPick={pick} onPoint={setActive} />
        {found.isError && asks && <p className="px-3 py-2 text-sm text-accent">The search did not work. Pages are still found.</p>}
        {missing.length > 0 && (
          <p className="px-3 py-2 text-[13px] text-gray-500 dark:text-gray-400">
            Not searched: {missing.map((source) => source.source).join(', ')}.
          </p>
        )}
        {asks && !found.isFetching && !found.isError && entries.length === 0 && (
          <p className="px-3 py-2 text-[13px] text-gray-500 dark:text-gray-400">Nothing found for "{settled}".</p>
        )}
        {!asks && entries.length === 0 && (
          <p className="px-3 py-2 text-[13px] text-gray-500 dark:text-gray-400">Type two letters or more. Enter opens the first line.</p>
        )}
      </div>
    </div>
  );
};

/** The search field of the whole app: Ctrl+K or Cmd+K, or a Search button in a menu. */
export const SearchPalette: React.FC = () => {
  const [isOpen, setIsOpen] = useState(false);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setIsOpen((open) => !open);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    const stop = onOpenSearch(() => setIsOpen(true));
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      stop();
    };
  }, []);

  return (
    <Modal isOpen={isOpen} onClose={() => setIsOpen(false)} title="Search" className="max-w-xl self-start mt-[10vh]">
      <SearchField onClose={() => setIsOpen(false)} />
    </Modal>
  );
};
