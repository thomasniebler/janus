import React, { useState } from 'react';
import { Check } from 'lucide-react';

import type { RepliesUIBlock } from '../../../lib/uiBlocks';
import { BlockFrame } from './BlockFrame';

export interface QuestionHandling {
  /** What the user already pressed, by block id; `null` is Skip. */
  answers?: Record<string, string | null>;
  /** Sends an answer, or skips with `null`; resolves to false when that did not work. */
  onAnswer: (block: RepliesUIBlock, option: number | null) => Promise<boolean>;
  /** While Janus works on a reply. */
  disabled?: boolean;
}

interface RepliesBlockProps {
  block: RepliesUIBlock;
  /** Absent: the buttons are disabled. */
  questions?: QuestionHandling;
}

const BUTTON_CLASS =
  'min-h-9 rounded-md border px-3 py-1.5 text-left text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 uiv2:rounded-none uiv4:min-h-11 uiv4:rounded-full uiv4:px-4';
const OPTION_CLASS =
  'border-primary bg-primary text-white hover:opacity-90 uiv2:border-v2-accent uiv2:bg-v2-accent uiv2:text-v2-bg uiv3:border-v3-accent uiv3:bg-v3-accent uiv4:border-v4-ink uiv4:bg-v4-ink uiv4:text-v4-sheet';
const SKIP_CLASS =
  'border-gray-300 bg-transparent text-gray-700 hover:bg-gray-100 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-gray-700 uiv4:border-v4-ink uiv4:text-v4-ink';

/** A question of Janus: its likely answers as buttons, and always Skip, which sends nothing and closes the topic. */
export const RepliesBlock: React.FC<RepliesBlockProps> = ({ block, questions }) => {
  const [isSending, setIsSending] = useState(false);
  const [failed, setFailed] = useState(false);
  const answer = questions?.answers?.[block.id];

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
      <BlockFrame kind="Question" title={block.title}>
        <p className="flex items-center gap-1.5 text-sm">
          {answer !== null && <Check size={14} aria-hidden="true" />}
          {answer ?? 'Skipped'}
        </p>
      </BlockFrame>
    );
  }
  const isDisabled = !questions || questions.disabled || isSending;
  return (
    <BlockFrame kind="Question" title={block.title}>
      <div className="flex flex-wrap gap-2">
        {block.options.map((option, index) => (
          <button key={index} type="button" disabled={isDisabled} onClick={() => press(index)} className={`${BUTTON_CLASS} ${OPTION_CLASS}`}>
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
    </BlockFrame>
  );
};
