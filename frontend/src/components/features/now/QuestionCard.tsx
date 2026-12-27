import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { plannerApi } from '../../../api';
import { questionApi } from '../../../lib/questionApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { Button } from '../../ui/Button';
import { CoachQuestionForm } from '../coaches/CoachQuestionForm';
import { plannerSuggestionsQueryKey, type OpenQuestion } from './openQuestions';

interface QuestionCardProps {
  questions: OpenQuestion[];
  /** Shown instead of a question while there is none. */
  idle: { title: string; detail: string };
}

const TITLE_CLASS = 'text-[2rem] font-semibold leading-[1.1] text-v4-ink [overflow-wrap:anywhere] xl:text-[2.6rem]';
const DETAIL_CLASS = 'mt-2.5 text-[17px] leading-snug text-v4-ink [overflow-wrap:anywhere] line-clamp-4';

/** Asks one open question at a time; "Later" moves it behind the others. */
export const QuestionCard: React.FC<QuestionCardProps> = ({ questions, idle }) => {
  const queryClient = useQueryClient();
  const [postponed, setPostponed] = useState<string[]>([]);
  const rank = (question: OpenQuestion) => postponed.indexOf(question.id);
  const [question, ...others] = [...questions].sort((a, b) => rank(a) - rank(b));

  const answer = useMutation({
    mutationFn: ({ id, approve }: { id: number; approve: boolean }) =>
      approve ? plannerApi.approveSuggestion(id) : plannerApi.dismissSuggestion(id),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: plannerSuggestionsQueryKey }),
        queryClient.invalidateQueries({ queryKey: ['dashboard'] }),
      ]),
  });

  const skip = useMutation({
    mutationFn: (conversationId: number) => questionApi.skip(conversationId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['conversations'] }),
  });
  const isPending = answer.isPending || skip.isPending;
  const error = answer.error ?? skip.error;

  if (!question) {
    return (
      <section aria-label="Next question">
        <h1 className={TITLE_CLASS}>{idle.title}</h1>
        <p className={DETAIL_CLASS}>{idle.detail}</p>
      </section>
    );
  }

  const postpone = () => {
    answer.reset();
    skip.reset();
    setPostponed((ids) => [...ids.filter((id) => id !== question.id), question.id]);
  };

  return (
    <section aria-label="Next question">
      <h1 className={TITLE_CLASS}>{question.title}</h1>
      {question.detail && <p className={DETAIL_CLASS}>{question.detail}</p>}
      {question.kind === 'coach' && (
        <div className="mt-5">
          <CoachQuestionForm key={question.id} coach={question.coach} />
        </div>
      )}
      <div className="mt-5 flex flex-wrap items-center gap-2.5">
        {question.kind === 'suggestion' && (
          <>
            <Button size="lg" isLoading={answer.isPending} onClick={() => answer.mutate({ id: question.suggestionId, approve: true })}>
              {question.yes}
            </Button>
            <Button size="lg" variant="secondary" disabled={answer.isPending} onClick={() => answer.mutate({ id: question.suggestionId, approve: false })}>
              No
            </Button>
          </>
        )}
        {question.kind === 'link' && (
          <>
            <Link
              to={question.to}
              className="inline-flex min-h-12 items-center rounded-full bg-v4-ink px-6 text-base font-semibold text-v4-sheet hover:bg-v4-plum"
            >
              {question.action}
            </Link>
            {question.skipConversationId !== undefined && (
              <Button size="lg" variant="secondary" isLoading={skip.isPending} onClick={() => skip.mutate(question.skipConversationId as number)}>
                Skip
              </Button>
            )}
          </>
        )}
        {others.length > 0 && (
          <button type="button" onClick={postpone} disabled={isPending} className="min-h-12 rounded-full px-4 text-base font-semibold text-v4-ink hover:bg-v4-ink/10">
            Later
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="mt-3 text-base font-medium text-accent">
          {requestErrorMessage(error, 'That did not work. Please try again.')}
        </p>
      )}
      {others.length > 0 && <p className="mt-3 text-[15px] text-v4-ink">Then {others.length} more.</p>}
    </section>
  );
};
