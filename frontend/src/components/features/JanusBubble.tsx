import React from 'react';

import { JanusMark } from '../ui/JanusMark';

const BUBBLE_CLASS = [
  'min-w-0 max-w-[88%] rounded-2xl rounded-tl-md bg-gray-100 px-4 py-3 text-sm text-gray-800 dark:bg-gray-800 dark:text-gray-100',
  'uiv2:rounded-none uiv2:border-l-2 uiv2:border-v2-accent uiv2:bg-v2-surface uiv2:text-v2-text',
  'uiv3:rounded-md uiv3:bg-v3-surface uiv3:text-v3-text',
  'uiv4:rounded-[22px] uiv4:rounded-tl-md uiv4:bg-v4-sheet uiv4:text-v4-ink',
].join(' ');

interface JanusBubbleProps {
  /** Whether Janus is writing it right now. */
  isActive?: boolean;
  children: React.ReactNode;
}

/** Something Janus says: the owl and a quiet bubble in the look of the active shell. */
export const JanusBubble: React.FC<JanusBubbleProps> = ({ isActive = false, children }) => (
  <div className="flex gap-2.5">
    <JanusMark className="mt-0.5 h-8 w-8 shrink-0" />
    <div className={`${BUBBLE_CLASS} ${isActive ? 'ring-2 ring-primary/40 uiv2:ring-v2-accent/40 uiv3:ring-v3-accent/40 uiv4:ring-v4-yellow' : ''}`}>
      {children}
    </div>
  </div>
);
