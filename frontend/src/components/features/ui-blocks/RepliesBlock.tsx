import React, { useState } from 'react';
import { Check } from 'lucide-react';

import type { RepliesUIBlock } from '../../../lib/uiBlocks';

export interface QuestionHandling {
  /** What the user already pressed, by block id; `null` is Skip. */
  answers?: Record<string, string | null>;
  /** Sends an answer, or skips with `null`; resolves to false when that did not work. */
  onAnswer: (block: RepliesUIBlock, option: number | null) => Promise<boolean>;
  /** While Janus works on a reply. */
  disabled?: boolean;
  /** The text the question stands under; a title it already contains is not repeated. */
  said?: string;
}

interface RepliesBlockProps {
  block: RepliesUIBlock;
  /** Absent: the buttons are disabled. */
  questions?: QuestionHandling;
}

const BUTTON_CLASS =
  'min-h-10 rounded-full px-4 py-1.5 text-left text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 uiv2:rounded-none uiv2:border uiv3:rounded-md';
const FIRST_CLASS =
  'bg-primary text-white hover:opacity-90 uiv2:border-v2-accent uiv2:bg-v2-accent uiv2:text-v2-bg uiv3:bg-v3-accent uiv3:text-[#1a0b07] uiv4:bg-v4-yellow uiv4:text-v4-ink uiv4:hover:bg-v4-peach';
const OPTION_CLASS =
  'bg-primary/10 text-primary hover:bg-primary/20 dark:text-gray-100 uiv2:border-v2-border uiv2:bg-transparent uiv2:text-v2-text uiv2:hover:border-v2-accent uiv3:bg-v3-text/10 uiv3:text-v3-text uiv3:hover:bg-v3-text/20 uiv4:bg-v4-surface-strong uiv4:text-v4-ink uiv4:hover:bg-v4-bg';
const SKIP_CLASS =
  'px-2 text-gray-500 underline-offset-4 hover:underline dark:text-gray-400 uiv2:border-transparent uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:px-3 uiv4:text-v4-ink-muted';

/** A question of Janus: its likely answers as buttons, and always Skip, which sends nothing and closes the topic. */
export const RepliesBlock: React.FC<RepliesBlockProps> = ({ block, questions }) => {
  const [isSending, setIsSending] = useState(false);
  const [failed, setFailed] = useState(false);
  const answer = questions?.answers?.[block.id];
  const label = block.title ? `Question: ${block.title}` : 'Question';
  const showsTitle = block.title && !questions?.said?.toLowerCase().includes(block.title.trim().toLowerCase());
  const title = showsTitle && <h4 className="mb-2 text-sm font-semibold">{block.title}</h4>;

  const press = async (option: number | null) => {
    if (!questions) return;
    setIsSending(true);
    setFailed(false);
    const worked = await questions.onAnswer(block, option);
    setIsSending(false);
    setFailed(!worked);
  };

  if (answer !== undefined) {
    return (
      <section aria-label={label} className="not-prose mt-1.5">
        {title}
        <p className="flex items-center gap-1.5 text-sm font-medium uiv4:text-v4-ink-muted">
          {answer !== null && <Check size={14} aria-hidden="true" />}
          {answer ?? 'Skipped'}
        </p>
      </section>
    );
  }
  const isDisabled = !questions || questions.disabled || isSending;
  return (
    <section aria-label={label} className="not-prose mt-2">
      {title}
      <div className="flex flex-wrap items-center gap-1.5">
        {block.options.map((option, index) => (
          <button
            key={index}
            type="button"
            disabled={isDisabled}
            onClick={() => press(index)}
            className={`${BUTTON_CLASS} ${index === 0 ? FIRST_CLASS : OPTION_CLASS}`}
          >
            {option}
          </button>
        ))}
        <button type="button" disabled={isDisabled} onClick={() => press(null)} className={`${BUTTON_CLASS} ${SKIP_CLASS}`}>
          Skip
        </button>
      </div>
      {failed && (
        <p role="alert" className="mt-2 text-xs font-medium text-red-700 dark:text-red-300">
          That did not work. Please try again.
        </p>
      )}
    </section>
  );
};
