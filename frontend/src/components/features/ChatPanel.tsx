import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';

import { useChatNavigation } from '../../contexts/chatNavigation';
import { useChatSession } from '../../contexts/chatSession';
import type { ConversationSummary } from '../../types';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { ChatInput } from './ChatInput';
import { ChatTranscript } from './ChatTranscript';
import { DelegatedTasksPanel } from './DelegatedTasksPanel';
import { SidePanelFold, SidePanelOverlay } from './side-panel/SidePanel';
import { InterruptedNotice, ThreadBar } from './ThreadBar';
import { TurnDetails } from './TurnDetails';
import { isThread, useContinueConversation, useSetThreadDone, useStartThread } from './chatThreads';
import { conversationTitle } from './conversationTitle';

interface ChatPanelProps {
  className: string;
  characterName: string;
  conversations: ConversationSummary[];
  /** Closes the thread shown beside the main chat; without it the thread leads back to the main chat. */
  onClosePane?: () => void;
}

/** One open chat: a thread's head, the transcript and the composer, on the nearest chat session. */
export const ChatPanel: React.FC<ChatPanelProps> = ({ className, characterName, conversations, onClosePane }) => {
  const { activeConversationId, connectionError, isBusy, isChatting, reconnect } = useChatSession();
  const { openConversation } = useChatNavigation();
  const startThread = useStartThread();
  const setDone = useSetThreadDone();
  const resume = useContinueConversation();
  const conversation = conversations.find((item) => item.id === activeConversationId);
  const main = conversations.find((item) => item.is_main);

  const continueReply = (id: number) => {
    if (connectionError) reconnect();
    resume.mutate(id);
  };

  return (
    <Card className={`flex flex-col ${className}`}>
      {conversation && isThread(conversation) && (
        <ThreadBar
          thread={conversation}
          title={conversationTitle(conversation)}
          isPane={onClosePane != null}
          onLeave={onClosePane ?? (() => main && openConversation(main))}
          onSetDone={(done) => setDone.mutate({ id: conversation.id, done })}
          isSaving={setDone.isPending}
          details={onClosePane && <TurnDetails />}
        />
      )}
      {connectionError && (
        <div className="mx-3 mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-700 dark:border-amber-900/30 dark:bg-amber-900/20 dark:text-amber-300">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <AlertCircle size={16} />
              <span>{connectionError}</span>
            </div>
            <Button type="button" variant="outline" size="sm" onClick={reconnect} icon={<RefreshCw size={14} />}>
              Reconnect
            </Button>
          </div>
        </div>
      )}
      {conversation?.state === 'interrupted' && !isBusy && (
        <InterruptedNotice
          conversation={conversation}
          onContinue={() => continueReply(conversation.id)}
          isStarting={resume.isPending}
        />
      )}
      {startThread.isError && (
        <p role="alert" className="mx-3 mt-3 text-sm text-red-600 dark:text-red-400">
          The thread could not be started. Please try again.
        </p>
      )}
      <DelegatedTasksPanel conversationId={activeConversationId} isChatting={isChatting} />
      <div className="relative flex min-h-0 flex-1 flex-col">
        <ChatTranscript
          label={onClosePane ? 'Thread messages' : 'Conversation history'}
          conversation={conversation}
          conversations={conversations}
          onContinueInThread={(start) => startThread.mutate(start)}
        />
        {!onClosePane && <SidePanelOverlay />}
      </div>
      {!onClosePane && <SidePanelFold />}
      <ChatInput characterName={characterName} />
    </Card>
  );
};
