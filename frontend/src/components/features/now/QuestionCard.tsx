import React, { useState } from 'react';
import { Link } from 'react-router-dom';

import type { WaitingItem } from '../../../lib/waitingApi';
import { ApprovalContent } from '../waiting/ApprovalContent';
import { WaitingAnswers } from '../waiting/WaitingAnswers';
import { waitingItemKey } from '../waiting/waitingQueries';
import { waitingDetail, waitingTitle } from '../waiting/waitingText';

interface QuestionCardProps {
  questions: WaitingItem[];
  /** Shown instead of a question while there is none. */
  idle: { title: string; detail: string };
}

const TITLE_CLASS = 'text-[2rem] font-semibold leading-[1.1] text-v4-ink [overflow-wrap:anywhere] xl:text-[2.6rem]';
const DETAIL_CLASS = 'mt-2.5 text-[17px] leading-snug text-v4-ink [overflow-wrap:anywhere] line-clamp-4';

/** Asks one open question at a time; "Later" moves it behind the others. */
export const QuestionCard: React.FC<QuestionCardProps> = ({ questions, idle }) => {
  const [postponed, setPostponed] = useState<string[]>([]);
  const rank = (item: WaitingItem) => postponed.indexOf(waitingItemKey(item));
  const [question, ...others] = [...questions].sort((a, b) => rank(a) - rank(b));

  if (!question) {
    return (
      <section aria-label="Next question">
        <h1 className={TITLE_CLASS}>{idle.title}</h1>
        <p className={DETAIL_CLASS}>{idle.detail}</p>
      </section>
    );
  }

  const key = waitingItemKey(question);
  const detail = waitingDetail(question);
  return (
    <section aria-label="Next question">
      <h1 className={TITLE_CLASS}>{waitingTitle(question)}</h1>
      {detail && <p className={DETAIL_CLASS}>{detail}</p>}
      {question.approval && <div className="mt-4"><ApprovalContent approval={question.approval} /></div>}
      <div className="mt-5">
        <WaitingAnswers key={key} item={question}>
          {others.length > 0 && (
            <button
              type="button"
              onClick={() => setPostponed((keys) => [...keys.filter((other) => other !== key), key])}
              className="min-h-11 rounded-full px-4 text-[15px] font-semibold text-v4-ink hover:bg-v4-ink/10"
            >
              Later
            </button>
          )}
        </WaitingAnswers>
      </div>
      {others.length > 0 && (
        <Link to="/waiting" className="mt-3 inline-flex min-h-11 items-center text-[15px] text-v4-ink underline underline-offset-4">
          Then {others.length} more
        </Link>
      )}
    </section>
  );
};
