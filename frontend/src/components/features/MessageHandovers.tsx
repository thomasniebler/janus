import React from 'react';

import { useChatNavigation } from '../../contexts/chatNavigation';
import { useChatSession } from '../../contexts/chatSession';
import type { Handover } from '../../lib/handoverApi';
import type { ConversationSummary } from '../../types';
import { HandoverLine } from './HandoverLine';
import { isDone, isThread } from './chatThreads';
import { useMoveHandover } from './handovers';

interface MessageHandoversProps {
  handovers: Handover[];
  conversations: ConversationSummary[];
}

/** Where the parts of one message of the user went. */
export const MessageHandovers: React.FC<MessageHandoversProps> = ({ handovers, conversations }) => {
  const { sendText, setDraft } = useChatSession();
  const { openConversation } = useChatNavigation();
  const move = useMoveHandover((text) => {
    if (!sendText(text)) setDraft(text);
  });
  return (
    <div className="mt-0.5 flex max-w-full flex-col items-end">
      {handovers.map((handover) => {
        const thread = conversations.find((other) => other.id === handover.thread_id);
        const isThis = move.variables?.handover.id === handover.id;
        return (
          thread && (
            <HandoverLine
              key={handover.id}
              thread={thread}
              others={conversations.filter((other) => isThread(other) && !isDone(other) && other.id !== thread.id)}
              part={handover.text}
              isMoving={move.isPending}
              hasFailed={move.isError && isThis}
              onOpen={() => openConversation(thread)}
              onMove={(target) => move.mutate({ handover, target })}
            />
          )
        );
      })}
    </div>
  );
};
