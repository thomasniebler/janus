import React from 'react';
import { MessagesSquare, RefreshCw, User } from 'lucide-react';

import { useChatSession, type ChatMessage } from '../../contexts/chatSession';
import { DEFAULT_AGENT_COLOR } from '../../lib/agentColors';
import { JanusBubble } from './JanusBubble';
import { JanusMarkdown } from './JanusMarkdown';
import { ToolCallInspector } from './ToolCallInspector';
import { MessageAttachments } from './ChatAttachments';
import { startedThreadId, type ThreadStart } from './chatThreads';
import { handoverIdOf } from './handovers';
import { TypingDots } from './TypingDots';
import { UIBlockList } from './ui-blocks/UIBlockView';

const AVATAR_CLASS = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0';

const RunningTools: React.FC<{ toolNames: string[] }> = ({ toolNames }) => (
  <div
    role="status"
    aria-live="polite"
    aria-atomic="true"
    className="mt-2 flex flex-wrap items-center gap-1.5 rounded-md border border-gray-200/80 bg-gray-100/70 px-2 py-1 text-[11px] text-gray-600 dark:border-gray-700 dark:bg-gray-800/70 dark:text-gray-300"
  >
    <RefreshCw size={11} className="animate-spin" aria-hidden="true" />
    <span className="sr-only">
      {toolNames.length === 1 ? `Running tool ${toolNames[0]}.` : `Running tools ${toolNames.join(', ')}.`}
    </span>
    <span className="font-medium" aria-hidden="true">
      {toolNames.length === 1 ? 'Running tool' : 'Running tools'}
    </span>
    {toolNames.map((toolName) => (
      <span
        key={toolName}
        aria-hidden="true"
        className="rounded-full border border-gray-300/80 bg-white/80 px-1.5 py-0.5 dark:border-gray-600 dark:bg-gray-900/70"
      >
        {toolName}
      </span>
    ))}
  </div>
);

const JanusMessage: React.FC<{ message: ChatMessage; isActive: boolean }> = ({ message, isActive }) => {
  const { activeToolCalls, sendText, answerToolApproval, answerQuestion, answerMail, isBusy } = useChatSession();
  // A started thread has its card under the message, what was passed on a line under the user's.
  const toolCalls = message.toolCalls?.filter((call) => startedThreadId(call) === null && handoverIdOf(call) === null);
  return (
    <JanusBubble isActive={isActive}>
        <article className="prose prose-sm max-w-none dark:prose-invert prose-p:my-0 prose-p:leading-snug prose-pre:my-2 prose-ul:my-2 prose-ol:my-2">
          <JanusMarkdown>{message.content}</JanusMarkdown>
        </article>
        {message.content === '' && !message.uiBlocks && <TypingDots color={DEFAULT_AGENT_COLOR} />}
        <UIBlockList
          blocks={message.uiBlocks}
          onAction={sendText}
          questions={{
            answers: message.questionAnswers,
            onAnswer: answerQuestion,
            onMail: answerMail,
            disabled: isBusy,
            canQueue: !isActive,
            said: message.content,
          }}
        />
        {toolCalls && toolCalls.length > 0 && (
          <ToolCallInspector calls={toolCalls} onAnswerApproval={answerToolApproval} />
        )}
        {isActive && activeToolCalls.length > 0 && <RunningTools toolNames={activeToolCalls} />}
    </JanusBubble>
  );
};

interface ChatMessageRowProps {
  message: ChatMessage;
  /** Whether this is the reply Janus is writing. */
  isActive: boolean;
  /** Moves a message of the user into a thread of its own (main chat only). */
  onContinueInThread?: (start: ThreadStart) => void;
  /** Where Janus passed a message of the user on to. */
  handovers?: React.ReactNode;
}

const UserMessage: React.FC<Omit<ChatMessageRowProps, 'isActive'>> = ({ message, onContinueInThread, handovers }) => (
  <div className="group/message flex flex-row-reverse gap-2.5">
    <div
      className={`${AVATAR_CLASS} bg-primary text-white uiv2:bg-v2-accent uiv2:text-v2-bg uiv3:bg-v3-accent uiv3:text-[#1a0b07]`}
    >
      <User size={16} />
    </div>
    <div className="flex max-w-[85%] flex-col items-end">
      {message.attachments && <MessageAttachments attachments={message.attachments} />}
      {message.content && <div className="max-w-full rounded-2xl rounded-tr-md uiv2:rounded-none uiv3:rounded-md uiv4:rounded-[22px] uiv4:rounded-tr-md bg-primary px-3.5 py-2 text-sm text-white uiv2:bg-v2-accent uiv2:text-v2-bg uiv3:bg-v3-accent uiv3:text-[#1a0b07]">
        <span className="whitespace-pre-wrap">{message.content}</span>
      </div>}
      {handovers}
      {onContinueInThread && !handovers && (
        <button
          type="button"
          onClick={() => onContinueInThread({ text: message.content, attachments: message.attachments })}
          className="mt-0.5 flex items-center gap-1 rounded px-1.5 py-1 text-[11px] text-gray-500 transition-opacity hover:text-primary focus-visible:opacity-100 dark:text-gray-400 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover/message:opacity-100"
        >
          <MessagesSquare size={11} aria-hidden="true" />
          Continue in a thread
        </button>
      )}
    </div>
  </div>
);

/** One message of the transcript; Janus's with its tool calls and UI blocks. */
export const ChatMessageRow: React.FC<ChatMessageRowProps> = ({ message, isActive, onContinueInThread, handovers }) =>
  message.role === 'user' ? (
    <UserMessage message={message} onContinueInThread={onContinueInThread} handovers={handovers} />
  ) : (
    <JanusMessage message={message} isActive={isActive} />
  );
