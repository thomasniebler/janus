import React, { useCallback, useId, useRef, useState } from 'react';
import { CornerDownRight } from 'lucide-react';

import { useDismiss } from '../../hooks/useDismiss';
import type { MoveTarget } from '../../lib/handoverApi';
import type { ConversationSummary } from '../../types';
import { conversationTitle } from './conversationTitle';

const MUTED = 'text-gray-500 dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted';
const MENU_CLASS =
  'absolute right-0 top-full z-10 max-h-72 w-64 max-w-[80vw] overflow-y-auto rounded-xl border border-gray-200 bg-white p-1.5 text-sm shadow-xl dark:border-gray-700 dark:bg-gray-900 uiv2:rounded-none uiv2:border-v2-border-bright uiv2:bg-v2-bg uiv3:rounded-md uiv3:border-v3-border uiv3:bg-v3-bg uiv4:border-v4-bg uiv4:bg-[#fffaf0] uiv4:text-v4-ink';
const ITEM_CLASS = 'block min-h-10 w-full truncate rounded-lg px-3 py-2 text-left hover:bg-gray-500/10 uiv2:rounded-none';

/** The menu opens inside the scrolling transcript: near its end, the last choices would be cut off. */
const showWhole = (menu: HTMLElement | null) => menu?.scrollIntoView?.({ block: 'nearest' });

interface HandoverLineProps {
  /** Where the words are now. */
  thread: ConversationSummary;
  /** Threads they could belong to instead. */
  others: ConversationSummary[];
  /** The words, shown when the message had more than them. */
  part?: string;
  isMoving?: boolean;
  hasFailed?: boolean;
  onOpen: () => void;
  onMove: (target: MoveTarget) => void;
}

/** Under a message of the user: the thread Janus passed it on to, and a way to put it elsewhere. */
export const HandoverLine: React.FC<HandoverLineProps> = ({ thread, others, part, isMoving, hasFailed, onOpen, onMove }) => {
  const [isOpen, setIsOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const menuId = useId();
  useDismiss(rootRef, isOpen, useCallback(() => setIsOpen(false), []));
  const title = conversationTitle(thread);
  const item = (label: string, target: MoveTarget) => (
    <li key={typeof target === 'string' ? target : target.threadId}>
      <button
        type="button"
        className={ITEM_CLASS}
        onClick={() => {
          setIsOpen(false);
          onMove(target);
        }}
      >
        {label}
      </button>
    </li>
  );
  return (
    <div ref={rootRef} data-testid="handover" className="relative max-w-full text-xs">
      <div className="flex items-center justify-end gap-2">
        <CornerDownRight size={13} className={`shrink-0 ${MUTED}`} aria-hidden="true" />
        <button
          type="button"
          aria-label={`Open thread ${title}`}
          title={part}
          onClick={onOpen}
          className="min-w-0 truncate py-1.5 font-semibold hover:underline"
        >
          {title}
        </button>
        <button
          type="button"
          aria-label={`Move from ${title}`}
          aria-expanded={isOpen}
          aria-controls={isOpen ? menuId : undefined}
          disabled={isMoving}
          onClick={() => setIsOpen((open) => !open)}
          className={`shrink-0 py-1.5 underline underline-offset-4 disabled:opacity-50 ${MUTED}`}
        >
          Move
        </button>
      </div>
      {hasFailed && <p role="alert" className="text-right text-red-600 dark:text-red-400">That could not be moved. Please try again.</p>}
      {isOpen && (
        <ul ref={showWhole} id={menuId} aria-label="Move to" className={MENU_CLASS}>
          {others.map((other) => item(conversationTitle(other), { threadId: other.id }))}
          {item('New thread', 'newThread')}
          {item('Keep in the main chat', 'mainChat')}
        </ul>
      )}
    </div>
  );
};
