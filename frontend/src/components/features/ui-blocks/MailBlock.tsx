import React, { useState } from 'react';
import { Check, Mail } from 'lucide-react';
import { Link } from 'react-router-dom';

import { mailTime, senderName } from '../../../lib/mailText';
import type { MailUIBlock } from '../../../lib/uiBlocks';
import type { QuestionHandling } from './RepliesBlock';
import { BUTTON_CLASS, FIRST_CLASS, OPTION_CLASS, SKIP_CLASS } from './answerButtons';

const MUTED_CLASS = 'text-[13px] text-gray-500 dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted';
const DRAFT_CLASS =
  'mt-3 rounded-lg bg-primary/5 px-3 py-2 text-sm dark:bg-white/5 uiv2:rounded-none uiv2:bg-v2-surface-muted uiv3:rounded-md uiv3:bg-v3-text/10 uiv4:rounded-2xl uiv4:bg-v4-surface-strong';

interface MailBlockProps {
  block: MailUIBlock;
  /** Absent: the mail can only be opened. */
  handling?: QuestionHandling;
}

/** What became of the draft: the text as it was sent, or that the user skipped it. */
const Outcome: React.FC<{ block: MailUIBlock; reply: string | null }> = ({ block, reply }) =>
  reply === null ? (
    <p className={`mt-3 ${MUTED_CLASS}`}>Skipped</p>
  ) : (
    <div className={DRAFT_CLASS}>
      <p className="flex items-center gap-1.5 font-medium">
        <Check size={14} aria-hidden="true" /> Sent to {block.mail.reply_to}
      </p>
      <p className="mt-1 whitespace-pre-wrap break-words">{reply}</p>
    </div>
  );

/** The draft of a reply, which leaves only with *Send reply*, as it stands here. */
const Draft: React.FC<{ block: MailUIBlock; draft: string; handling: QuestionHandling }> = ({ block, draft, handling }) => {
  const [reply, setReply] = useState(draft);
  const [isEditing, setIsEditing] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const isDisabled = !handling.onMail || handling.disabled || isSending;

  const settle = async (text: string | null) => {
    if (!handling.onMail) return;
    setIsSending(true);
    setProblem(null);
    const failure = await handling.onMail(block, text);
    setIsSending(false);
    setProblem(failure);
  };

  return (
    <>
      <div className={DRAFT_CLASS}>
        <p className={`break-words ${MUTED_CLASS}`}>My draft, to {block.mail.reply_to}</p>
        {isEditing ? (
          <textarea
            aria-label="Your reply"
            value={reply}
            onChange={(event) => setReply(event.target.value)}
            rows={Math.min(12, Math.max(4, reply.split('\n').length + 1))}
            className="mt-1 w-full resize-y rounded-md border border-gray-300 bg-white p-2 text-base dark:border-gray-600 dark:bg-gray-900 md:text-sm uiv2:rounded-none uiv2:border-v2-border uiv2:bg-v2-bg uiv3:border-v3-border uiv3:bg-v3-bg uiv4:border-v4-bg uiv4:bg-[#fffaf0] uiv4:text-v4-ink"
          />
        ) : (
          <p className="mt-1 whitespace-pre-wrap break-words">{reply}</p>
        )}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          disabled={isDisabled || reply.trim() === ''}
          onClick={() => settle(reply)}
          className={`${BUTTON_CLASS} ${FIRST_CLASS}`}
        >
          {isSending ? 'Sending…' : 'Send reply'}
        </button>
        <button
          type="button"
          disabled={isSending}
          onClick={() => setIsEditing((editing) => !editing)}
          className={`${BUTTON_CLASS} ${OPTION_CLASS}`}
        >
          {isEditing ? 'Done editing' : 'Edit'}
        </button>
        <OpenMail block={block} />
        <button type="button" disabled={isDisabled} onClick={() => settle(null)} className={`${BUTTON_CLASS} ${SKIP_CLASS}`}>
          Skip
        </button>
      </div>
      {problem && (
        <p role="alert" className="mt-2 text-xs font-medium text-red-700 dark:text-red-300">
          {problem}
        </p>
      )}
    </>
  );
};

const OpenMail: React.FC<{ block: MailUIBlock }> = ({ block }) => (
  <Link to={`/emails?email=${block.email_id}`} className={`inline-flex items-center ${BUTTON_CLASS} ${OPTION_CLASS}`}>
    Open mail
  </Link>
);

/** A mail of the user, what it is about, and the draft of a reply with its buttons. */
export const MailBlock: React.FC<MailBlockProps> = ({ block, handling }) => {
  const answer = handling?.answers?.[block.id];
  const subject = block.mail.subject || '(no subject)';
  const isOpen = answer === undefined;
  return (
    <section
      aria-label={`Mail: ${subject}`}
      className="not-prose mt-2 rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900/60 uiv2:rounded-none uiv2:border-v2-border-bright uiv2:bg-v2-bg uiv3:rounded-md uiv3:border-v3-border uiv3:bg-v3-bg uiv4:rounded-[22px] uiv4:border-v4-bg uiv4:bg-[#fffaf0] uiv4:text-v4-ink"
    >
      <div className="flex gap-3">
        <span className="hidden h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary sm:flex uiv2:text-v2-accent uiv3:text-v3-accent uiv4:bg-v4-surface-strong uiv4:text-v4-ink">
          <Mail size={16} aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-3">
            <h4 className="min-w-0 break-words text-[15px] font-semibold">{subject}</h4>
            <span className={`shrink-0 ${MUTED_CLASS}`}>{mailTime(block.mail.received_at)}</span>
          </div>
          <p className={`truncate ${MUTED_CLASS}`}>{senderName(block.mail.sender)}</p>
          {block.note && <p className="mt-1 whitespace-pre-wrap break-words text-sm">{block.note}</p>}
        </div>
      </div>
      {block.done && (
        <p className="mt-2 flex items-start gap-1.5 text-sm font-medium text-primary dark:text-gray-100 uiv2:text-v2-accent uiv3:text-v3-accent uiv4:text-v4-ink">
          <Check size={14} aria-hidden="true" className="mt-1 shrink-0" />
          {block.done}
        </p>
      )}
      {answer !== undefined && <Outcome block={block} reply={answer} />}
      {isOpen && block.draft && handling && <Draft block={block} draft={block.draft} handling={handling} />}
      {(!isOpen || !block.draft || !handling) && (
        <div className="mt-3">
          <OpenMail block={block} />
        </div>
      )}
    </section>
  );
};
