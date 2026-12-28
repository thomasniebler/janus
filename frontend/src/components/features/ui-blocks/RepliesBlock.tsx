import React, { useState } from 'react';
import { Check } from 'lucide-react';

import type { MailUIBlock, RepliesUIBlock } from '../../../lib/uiBlocks';
import { BUTTON_CLASS, FIRST_CLASS, OPTION_CLASS, SKIP_CLASS } from './answerButtons';

export interface QuestionHandling {
  /** What the user already pressed, by block id; `null` is Skip. */
  answers?: Record<string, string | null>;
  /** Sends an answer, or skips with `null`; resolves to false when that did not work. */
  onAnswer: (block: RepliesUIBlock, option: number | null) => Promise<boolean>;
  /** Sends the reply on a mail card, or skips it with `null`; resolves to what went wrong, or null. */
  onMail?: (block: MailUIBlock, reply: string | null) => Promise<string | null>;
  /** While Janus works on a reply. */
  disabled?: boolean;
  /** Answers given while Janus works on a reply wait for their turn, so questions stay open for them. */
  canQueue?: boolean;
  /** The text the question stands under; a title it already contains is not repeated. */
  said?: string;
}

interface RepliesBlockProps {
  block: RepliesUIBlock;
  /** Absent: the buttons are disabled. */
  questions?: QuestionHandling;
}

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
  const isDisabled = !questions || (questions.disabled && !questions.canQueue) || isSending;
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
