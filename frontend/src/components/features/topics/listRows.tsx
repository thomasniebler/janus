import React from 'react';

const MUTED = 'text-xs text-gray-500 dark:text-gray-400';

type ListRowProps = {
  title: string;
  detail: string;
  /** Something to look at, such as a proposed text. */
  alert?: string | null;
  note?: string | null;
  isOpen: boolean;
  onOpen: () => void;
};

/** One line of a list: what it is called, a date or kind, and what is special about it. */
export const ListRow: React.FC<ListRowProps> = ({ title, detail, alert, note, isOpen, onOpen }) => (
  <button
    type="button"
    onClick={onOpen}
    aria-current={isOpen ? 'true' : undefined}
    className={`flex min-w-0 flex-1 items-baseline gap-2 rounded-lg px-2 py-2 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-800 ${
      isOpen ? 'bg-gray-100 dark:bg-gray-800' : ''
    }`}
  >
    <span className="min-w-0 flex-1">
      <span className="block break-words font-medium">{title}</span>
      {alert && <span className="block text-xs text-amber-700 dark:text-amber-400">{alert}</span>}
      {note && <span className={`block ${MUTED}`}>{note}</span>}
    </span>
    <span className={`shrink-0 ${MUTED}`}>{detail}</span>
  </button>
);

/** Shows the next rows of a long list. */
export const MoreRows: React.FC<{ hidden: number; what: string; onMore: () => void }> = ({ hidden, what, onMore }) =>
  hidden > 0 ? (
    <button type="button" className="px-2 py-1 text-sm text-primary hover:underline" onClick={onMore}>
      {hidden} more {what}
    </button>
  ) : null;
