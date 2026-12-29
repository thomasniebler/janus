import React, { useEffect, useRef } from 'react';
import { MessagesSquare } from 'lucide-react';

import { hasOpenQuestion, toQuestionAnswers, toUIBlockPayloads } from '../../lib/uiBlocks';
import type { ConversationSummary, ThreadReport } from '../../types';
import { JanusBubble } from './JanusBubble';
import { JanusMarkdown } from './JanusMarkdown';
import { ThreadStateMarker } from './ThreadCard';
import { ThreadCloseQuestion } from './ThreadCloseQuestion';
import { ThreadDoneNote } from './ThreadDoneNote';
import { useAnswerReport, useAnswerReportMail, useMarkThreadRead } from './chatThreads';
import { isJanusStarted } from './janusConversations';
import { UIBlockList } from './ui-blocks/UIBlockView';

/** Calls `onSeen` once the element is on the screen of a visible tab, while `isWanted`. */
const useSeen = (isWanted: boolean, onSeen: () => void) => {
  const ref = useRef<HTMLDivElement>(null);
  const onSeenRef = useRef(onSeen);
  useEffect(() => {
    onSeenRef.current = onSeen;
  });
  useEffect(() => {
    const element = ref.current;
    if (!isWanted || !element || typeof IntersectionObserver === 'undefined') return;
    let isOnScreen = false;
    const check = () => {
      if (isOnScreen && document.visibilityState === 'visible') onSeenRef.current();
    };
    const observer = new IntersectionObserver((entries) => {
      isOnScreen = entries[entries.length - 1].isIntersecting;
      check();
    });
    observer.observe(element);
    document.addEventListener('visibilitychange', check);
    return () => {
      observer.disconnect();
      document.removeEventListener('visibilitychange', check);
    };
  }, [isWanted]);
  return ref;
};

interface JanusPostProps {
  thread: ConversationSummary;
  report: ThreadReport;
  title: string;
  /** Whether the thread is open beside the main chat; its question is answered there then. */
  isOpen?: boolean;
  /** Opens the thread. */
  onOpen: () => void;
}

const BUSY_STATES = ['running', 'waiting', 'approval', 'interrupted'];

/**
 * What a thread has to say, as a message in the main chat: a question of Janus with its answers as
 * buttons, or a result nobody has seen yet. Seen here, it counts as read, unless it waits for an answer.
 */
export const JanusPost: React.FC<JanusPostProps> = ({ thread, report, title, isOpen = false, onOpen }) => {
  const answerReport = useAnswerReport(thread.id);
  const answerMail = useAnswerReportMail(thread.id);
  const { mutate: markRead, isPending, isError } = useMarkThreadRead();
  const isAskedBeside = isOpen && hasOpenQuestion(report.ui_blocks);
  const isBusy = BUSY_STATES.includes(thread.state ?? '');
  const isWanted = thread.unread === true && !hasOpenQuestion(report.ui_blocks) && !isPending && !isError;
  const ref = useSeen(isWanted, () => markRead(thread.id));

  return (
    <div ref={ref} role="group" aria-label={title} data-testid="janus-post">
      <JanusBubble>
        <div className="flex items-baseline justify-between gap-4">
          <h3 className="min-w-0 font-semibold">{title}</h3>
          <button
            type="button"
            onClick={onOpen}
            aria-label={`Open thread ${title}`}
            className="flex shrink-0 items-center gap-1 rounded py-1 text-xs text-gray-500 hover:underline dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted"
          >
            <MessagesSquare size={12} aria-hidden="true" />
            Thread
          </button>
        </div>
        <article className="prose prose-sm max-w-none dark:prose-invert prose-p:my-1 prose-p:leading-snug">
          <JanusMarkdown>{report.is_cut ? `${report.content}…` : report.content}</JanusMarkdown>
        </article>
        {report.is_cut && (
          <button type="button" onClick={onOpen} className="mt-1 text-xs font-medium underline underline-offset-4">
            Read the rest in the thread
          </button>
        )}
        {isAskedBeside && (
          <p className="mt-2 text-xs text-gray-500 dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted">
            Janus waits for your answer in the thread beside.
          </p>
        )}
        <UIBlockList
          blocks={isAskedBeside ? [] : toUIBlockPayloads(report.ui_blocks)}
          onAction={() => {
            onOpen(); // a tool runs in the thread, where its approval and result show
            return true;
          }}
          questions={{
            answers: toQuestionAnswers(report.ui_blocks),
            onAnswer: answerReport,
            onMail: answerMail,
            disabled: isBusy,
            said: `${title}\n${report.content}`,
          }}
        />
        <ThreadDoneNote thread={thread} title={title} />
        {isBusy && <ThreadStateMarker thread={thread} className="mt-2" />}
        {/* A thread with a card is asked about there. */}
        {isJanusStarted(thread) && <ThreadCloseQuestion thread={thread} showTask className="mt-2" />}
      </JanusBubble>
    </div>
  );
};
