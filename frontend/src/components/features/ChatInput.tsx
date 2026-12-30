import React, { useCallback } from 'react';

import { useChatSession } from '../../contexts/chatSession';
import { useDictation } from '../../hooks/useDictation';
import { useSpeech } from '../../hooks/useSpeech';
import { useTalkMode } from '../../hooks/useTalkMode';
import { describeActivity } from './chatActivity';
import { ChatComposerView } from './ChatComposer';
import { TalkModePanel } from './TalkModePanel';

interface ChatInputProps {
  /** Janus's character name, for what it is doing. */
  characterName: string;
}

/**
 * The bottom of a chat view, wired to the tab's chat session: the message input with
 * dictation, or talk mode once the user starts it.
 */
export const ChatInput: React.FC<ChatInputProps> = ({ characterName }) => {
  const chat = useChatSession();
  const { draft, setDraft } = chat;
  const speech = useSpeech(chat.activeConversationId);
  const talk = useTalkMode(speech);
  const appendDictated = useCallback(
    (text: string) => setDraft(`${draft}${draft && !draft.endsWith(' ') ? ' ' : ''}${text}`),
    [draft, setDraft]
  );
  const dictation = useDictation(speech, appendDictated);
  const last = chat.messages[chat.messages.length - 1];
  const activity = describeActivity({
    name: characterName,
    isBusy: chat.isBusy,
    isChatting: chat.isChatting,
    isStopping: chat.isStopping,
    activeToolCalls: chat.activeToolCalls,
    replyHasText: chat.isChatting && last?.role === 'assistant' && last.content.trim() !== '',
  });

  if (talk.state !== 'off') return <TalkModePanel talk={talk} characterName={characterName} activity={activity} />;

  const startTalk = () => {
    dictation.stop();
    talk.start();
  };

  return (
    <ChatComposerView
      draft={draft}
      onDraftChange={setDraft}
      files={chat.draftAttachments}
      onAddFiles={chat.addFiles}
      onRemoveFile={chat.removeFile}
      onSend={() => {
        dictation.stop();
        chat.sendMessage();
      }}
      isBusy={chat.isBusy}
      isStopping={chat.isStopping}
      onStop={chat.stopReply}
      activity={activity}
      queued={chat.queuedMessages}
      onRemoveQueued={chat.removeQueuedMessage}
      onEditQueued={chat.editQueuedMessage}
      onSendQueuedNow={chat.sendQueuedNow}
      dictation={dictation}
      onStartTalk={talk.supported ? startTalk : undefined}
    />
  );
};
