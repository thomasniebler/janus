import React from 'react';
import { MessagesSquare, RefreshCw, Sparkles, User } from 'lucide-react';

import { useChatSession, type ChatMessage } from '../../contexts/chatSession';
import { DEFAULT_AGENT_COLOR, withAlpha } from '../../lib/agentColors';
import { JanusMarkdown } from './JanusMarkdown';
import { ToolCallInspector } from './ToolCallInspector';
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
  const { activeToolCalls, sendText, answerToolApproval, answerQuestion, isBusy } = useChatSession();
  const color = DEFAULT_AGENT_COLOR;
  return (
    <div className="flex gap-2.5">
      <div className={AVATAR_CLASS} style={{ backgroundColor: withAlpha(color, '1A'), color }}>
        <Sparkles size={16} />
      </div>
      <div
        className="max-w-[85%] rounded-2xl rounded-tl-none border px-3.5 py-2 text-sm text-gray-800 dark:text-gray-200"
        style={{
          backgroundColor: withAlpha(color, '0F'),
          borderColor: withAlpha(color, isActive ? 'AA' : '4D'),
          ...(isActive && { boxShadow: `0 0 0 2px ${withAlpha(color, '33')}` }),
        }}
      >
        <article className="prose prose-sm max-w-none dark:prose-invert prose-p:my-2 prose-pre:my-2 prose-ul:my-2 prose-ol:my-2">
          <JanusMarkdown>{message.content}</JanusMarkdown>
        </article>
        {message.content === '' && !message.uiBlocks && <TypingDots color={color} />}
        <UIBlockList
          blocks={message.uiBlocks}
          onAction={sendText}
          questions={{ answers: message.questionAnswers, onAnswer: answerQuestion, disabled: isBusy }}
        />
        {message.toolCalls && message.toolCalls.length > 0 && (
          <ToolCallInspector calls={message.toolCalls} onAnswerApproval={answerToolApproval} />
        )}
        {isActive && activeToolCalls.length > 0 && <RunningTools toolNames={activeToolCalls} />}
      </div>
    </div>
  );
};

const UserMessage: React.FC<{ message: ChatMessage; onContinueInThread?: (text: string) => void }> = ({
  message,
  onContinueInThread,
}) => (
  <div className="group/message flex flex-row-reverse gap-2.5">
    <div
      className={`${AVATAR_CLASS} bg-primary text-white uiv2:bg-v2-accent uiv2:text-v2-bg uiv3:bg-v3-accent uiv3:text-[#1a0b07]`}
    >
      <User size={16} />
    </div>
    <div className="flex max-w-[85%] flex-col items-end">
      <div className="max-w-full rounded-2xl rounded-tr-none bg-primary px-3.5 py-2 text-sm text-white uiv2:bg-v2-accent uiv2:text-v2-bg uiv3:bg-v3-accent uiv3:text-[#1a0b07]">
        <span className="whitespace-pre-wrap">{message.content}</span>
      </div>
      {onContinueInThread && (
        <button
          type="button"
          onClick={() => onContinueInThread(message.content)}
          className="mt-0.5 flex items-center gap-1 rounded px-1.5 py-1 text-[11px] text-gray-500 transition-opacity hover:text-primary focus-visible:opacity-100 dark:text-gray-400 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover/message:opacity-100"
        >
          <MessagesSquare size={11} aria-hidden="true" />
          Continue in a thread
        </button>
      )}
    </div>
  </div>
);

interface ChatMessageRowProps {
  message: ChatMessage;
  /** Whether this is the reply Janus is writing. */
  isActive: boolean;
  /** Moves a message of the user into a thread of its own (main chat only). */
  onContinueInThread?: (text: string) => void;
}

/** One message of the transcript; Janus's with its tool calls and UI blocks. */
export const ChatMessageRow: React.FC<ChatMessageRowProps> = ({ message, isActive, onContinueInThread }) =>
  message.role === 'user' ? (
    <UserMessage message={message} onContinueInThread={onContinueInThread} />
  ) : (
    <JanusMessage message={message} isActive={isActive} />
  );
