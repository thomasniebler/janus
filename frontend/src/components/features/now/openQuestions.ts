import { useQuery } from '@tanstack/react-query';

import { plannerApi } from '../../../api';
import { formatServerDateTime } from '../../../lib/serverTime';
import type { Coach } from '../../../lib/coachesApi';
import type { ConversationSummary, PlannerSuggestion } from '../../../types';
import { useCoaches, withQuestion } from '../coaches/coachQuestions';
import { QUESTION_TITLES, amount } from '../coaches/coachText';
import { isJanusStarted, useConversations } from '../janusConversations';
import { useWaitingPeerQuestionCount } from '../peerQuestionCount';
import { useOpenProposalCount } from '../triggers/triggerProposalCount';

export const plannerSuggestionsQueryKey = ['planner', 'suggestions'] as const;

/** Something that waits for the user's answer: a planner suggestion or a coach's question answered in place, or a link to where it is answered. */
export type OpenQuestion = { id: string; title: string; detail: string | null } & (
  | { kind: 'suggestion'; suggestionId: number; yes: string }
  | { kind: 'coach'; coach: Coach }
  | { kind: 'link'; to: string; action: string; /** Set when it can be skipped without opening it. */ skipConversationId?: number }
);

const SUGGESTION_WORDING: Record<
  PlannerSuggestion['suggestion_type'],
  { ask: (title: string) => string; yes: string }
> = {
  task: { ask: (title) => `Add “${title}” to your tasks?`, yes: 'Yes, add it' },
  event: { ask: (title) => `Put “${title}” in your calendar?`, yes: 'Yes, add it' },
  task_update: { ask: (title) => `Update the task “${title}”?`, yes: 'Yes, update it' },
  event_update: { ask: (title) => `Update the event “${title}”?`, yes: 'Yes, update it' },
};

const suggestionDetail = (suggestion: PlannerSuggestion): string | null => {
  const when = formatServerDateTime(suggestion.start_time ?? suggestion.due_at, {
    weekday: 'short', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
  });
  const from = suggestion.source_email_sender ? `From a mail by ${suggestion.source_email_sender}` : null;
  return [when, from, suggestion.reason].filter(Boolean).join(' · ') || null;
};

const suggestionQuestion = (suggestion: PlannerSuggestion): OpenQuestion => {
  const { ask, yes } = SUGGESTION_WORDING[suggestion.suggestion_type];
  return {
    id: `suggestion-${suggestion.id}`,
    kind: 'suggestion',
    suggestionId: suggestion.id,
    title: ask(suggestion.title?.trim() || 'Untitled'),
    detail: suggestionDetail(suggestion),
    yes,
  };
};

const conversationQuestion = (conversation: ConversationSummary): OpenQuestion => {
  const title = conversation.title?.trim() || 'a chat';
  const needsApproval = conversation.activity === 'approval';
  return {
    id: `conversation-${conversation.id}`,
    kind: 'link',
    title: needsApproval ? 'May I go on?' : 'I have something for you.',
    detail: needsApproval ? `I need your approval in “${title}”.` : title,
    to: `/chat?conversation=${conversation.id}`,
    action: needsApproval ? 'Take a look' : 'Read it',
    skipConversationId: needsApproval ? undefined : conversation.id,
  };
};

const coachQuestion = (coach: Coach): OpenQuestion[] => {
  if (!coach.question) return [];
  const planned = coach.question.planned;
  return [{
    id: `coach-${coach.question.id}`,
    kind: 'coach',
    coach,
    title: QUESTION_TITLES[coach.question.kind],
    detail: planned === null ? coach.name : `${coach.name}, ${amount(planned)} ${coach.unit} planned`,
  }];
};

const settingsQuestion = (id: string, title: string, to: string): OpenQuestion => ({
  id, kind: 'link', title, detail: null, to, action: 'Take a look',
});

export interface OpenQuestions {
  /** The most pressing first: approvals, then coaches, then suggestions, then the rest. */
  questions: OpenQuestion[];
  /** Janus stands still until the user approves a tool call. */
  approvalWaiting: boolean;
  isLoading: boolean;
  isError: boolean;
}

/** Everything that waits for the user's answer, from the queries the other shells show as badges and cards. */
export const useOpenQuestions = (): OpenQuestions => {
  const suggestions = useQuery({
    queryKey: plannerSuggestionsQueryKey,
    queryFn: async () => (await plannerApi.getSuggestions()).data,
    refetchInterval: 30000,
  });
  const { data: conversations = [] } = useConversations();
  const peerQuestions = useWaitingPeerQuestionCount();
  const proposals = useOpenProposalCount();
  const coaches = useCoaches();

  const approvals = conversations.filter((conversation) => conversation.activity === 'approval');
  const news = conversations.filter(
    (conversation) => isJanusStarted(conversation) && conversation.unread && conversation.activity !== 'approval'
  );
  return {
    questions: [
      ...approvals.map(conversationQuestion),
      ...(peerQuestions > 0
        ? [settingsQuestion('peers', `May I answer ${peerQuestions === 1 ? 'a question' : `${peerQuestions} questions`} from another agent?`, '/settings?tab=tools')]
        : []),
      ...withQuestion(coaches.data).flatMap(coachQuestion),
      ...(suggestions.data ?? []).map(suggestionQuestion),
      ...news.map(conversationQuestion),
      ...(proposals > 0
        ? [settingsQuestion('automations', `I have ${proposals === 1 ? 'an idea' : `${proposals} ideas`} for what I could do on my own.`, '/settings?tab=runtime')]
        : []),
    ],
    approvalWaiting: approvals.length > 0,
    isLoading: suggestions.isLoading,
    isError: suggestions.isError,
  };
};
