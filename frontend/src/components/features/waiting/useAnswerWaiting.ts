import { useMutation, useQueryClient } from '@tanstack/react-query';

import { memoryApi, plannerApi, triggerDefinitionApi } from '../../../api';
import { memoryProposalsApi } from '../../../lib/memoryProposalsApi';
import { questionApi } from '../../../lib/questionApi';
import { relevantMailApi } from '../../../lib/relevantMailApi';
import { vacationApi } from '../../../lib/vacationApi';
import { waitingApi, waitingQueryKey, type WaitingItem, type WaitingList } from '../../../lib/waitingApi';
import { waitingItemKey } from './waitingQueries';

const MEMORY_CHECK_PREFIX = 'Is this still true? ';

/** An entry Janus is unsure about is remembered or dropped; an old fact is confirmed or forgotten. */
const answerMemory = (item: WaitingItem, isYes: boolean) => {
  if (item.kind === 'memory_question') return memoryProposalsApi.answer(item.id, isYes);
  // Sending the summary back unchanged is how the user confirms a fact; the title carries it after the question.
  return isYes ? memoryApi.update(item.id, { summary: item.title.replace(MEMORY_CHECK_PREFIX, '') }) : memoryApi.delete(item.id);
};

/** Yes, No (or Skip), or the position of one of the question's answers. */
export type WaitingAnswer = 'yes' | 'no' | number;

const send = (item: WaitingItem, answer: WaitingAnswer): Promise<unknown> => {
  const isYes = answer === 'yes';
  switch (item.kind) {
    case 'approval':
      return waitingApi.answerApproval(item.id, isYes ? 'approve' : 'deny');
    case 'question': {
      if (!item.thread || !item.question) break;
      const option = typeof answer === 'number' ? answer : null;
      return questionApi.answer(item.thread.id, item.question.block_id, option, { send: option !== null });
    }
    case 'planner_suggestion':
      return isYes ? plannerApi.approveSuggestion(item.id) : plannerApi.dismissSuggestion(item.id);
    case 'mail':
      return relevantMailApi.skip(item.id);
    case 'conversation':
      return questionApi.skip(item.id);
    case 'trigger_proposal':
      return triggerDefinitionApi.rejectProposal(item.id);
    case 'vacation_proposal':
      return vacationApi.dismiss(item.id);
    case 'memory_question':
    case 'memory_check':
      return answerMemory(item, isYes);
  }
  return Promise.reject(new Error('This cannot be answered here.'));
};

/** What else shows an item of a kind. */
const SHOWN_IN: Partial<Record<WaitingItem['kind'], string[]>> = {
  approval: ['conversations'],
  question: ['conversations'],
  conversation: ['conversations'],
  mail: ['relevant-mail'],
  planner_suggestion: ['planner', 'dashboard', 'suggestion-counts'],
  trigger_proposal: ['trigger-proposals'],
  vacation_proposal: ['vacation'],
  memory_check: ['memory-facts'],
  memory_question: ['memory-facts'],
};

/** Answers items in place; an answered one leaves the list at once. */
export const useAnswerWaiting = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ item, answer }: { item: WaitingItem; answer: WaitingAnswer }) => send(item, answer),
    onSuccess: (_result, { item }) => {
      queryClient.setQueryData<WaitingList>(waitingQueryKey, (list) =>
        list && { ...list, items: list.items.filter((other) => waitingItemKey(other) !== waitingItemKey(item)) }
      );
      return Promise.all(
        [...waitingQueryKey, ...(SHOWN_IN[item.kind] ?? [])].map((key) => queryClient.invalidateQueries({ queryKey: [key] }))
      );
    },
    // Someone may have answered it elsewhere: show what is still true.
    onError: () => queryClient.invalidateQueries({ queryKey: waitingQueryKey }),
  });
};
