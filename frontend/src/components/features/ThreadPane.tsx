import React from 'react';
import { useQuery } from '@tanstack/react-query';

import { characterApi } from '../../api';
import { ChatSessionProvider } from '../../contexts/ChatSessionContext';
import { ChatPanel } from './ChatPanel';
import { ChatTurnStatus } from './TurnTimeline';
import { useConversations } from './janusConversations';

interface ThreadPaneProps {
  userId: number;
  threadId: number;
  onClose: () => void;
}

/** A thread open beside the main chat, on a chat session of its own. */
export const ThreadPane: React.FC<ThreadPaneProps> = ({ userId, threadId, onClose }) => {
  const { data: conversations = [] } = useConversations();
  const { data: character } = useQuery({
    queryKey: ['character-profile'],
    queryFn: async () => (await characterApi.get()).data,
  });
  return (
    <ChatSessionProvider userId={userId} pinnedConversationId={threadId}>
      <div data-janus-chat="" className="flex h-full min-h-0 flex-col gap-4">
        <ChatTurnStatus />
        <ChatPanel
          className="min-h-[18rem] flex-1"
          characterName={character?.name ?? 'Janus'}
          conversations={conversations}
          onClosePane={onClose}
        />
      </div>
    </ChatSessionProvider>
  );
};
