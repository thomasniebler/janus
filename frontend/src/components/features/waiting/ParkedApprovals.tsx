import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { useChatSession, type ToolApprovalAnswer } from '../../../contexts/chatSession';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { waitingApi, waitingQueryKey } from '../../../lib/waitingApi';
import { ToolApprovalCard } from '../ToolApprovalCard';
import { useWaiting } from './waitingQueries';

/** The approval cards of the open chat whose reply already went on: they stay at its end until the user answers. */
export const ParkedApprovals: React.FC = () => {
  const { activeConversationId, messages } = useChatSession();
  const queryClient = useQueryClient();
  const { data } = useWaiting();
  const [answers, setAnswers] = useState<Record<string, ToolApprovalAnswer | undefined>>({});
  const answer = useMutation({
    mutationFn: ({ id, decision }: { id: number; callId: string; decision: ToolApprovalAnswer }) => waitingApi.answerApproval(id, decision),
    onMutate: ({ callId, decision }) => setAnswers((sent) => ({ ...sent, [callId]: decision })),
    onError: (_error, { callId }) => setAnswers((sent) => ({ ...sent, [callId]: undefined })),
    onSettled: () => queryClient.invalidateQueries({ queryKey: waitingQueryKey }),
  });
  // A card of the running reply stands under its call.
  const live = new Set(messages.flatMap((message) => message.toolCalls ?? []).filter((call) => call.approvalRequest).map((call) => call.call_id));
  const parked = (data?.items ?? []).filter(
    (item) => item.approval && item.thread?.id === activeConversationId && !live.has(item.approval.call_id)
  );
  return (
    <>
      {parked.map(
        ({ id, approval }) =>
          approval && (
            <ToolApprovalCard
              key={id}
              request={{ ...approval, args_truncated: false }}
              answer={answers[approval.call_id]}
              onAnswer={(callId, decision) => answer.mutate({ id, callId, decision })}
            />
          )
      )}
      {answer.isError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {requestErrorMessage(answer.error, 'Your answer could not be sent. Please try again.')}
        </p>
      )}
    </>
  );
};
