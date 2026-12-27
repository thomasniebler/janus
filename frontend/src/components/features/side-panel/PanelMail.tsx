import React from 'react';
import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router-dom';

import { useChatSession } from '../../../contexts/chatSession';
import { mailTime, senderName } from '../../../lib/mailText';
import type { Email } from '../../../types';
import { BUTTON_CLASS, FIRST_CLASS, SKIP_CLASS } from '../ui-blocks/answerButtons';
import { MUTED_CLASS } from './panelStyles';
import { useRelevantMail, useSkipMail } from './relevantMail';

const MailRow: React.FC<{ email: Email; children?: React.ReactNode }> = ({ email, children }) => (
  <li data-ui-item={`email:${email.id}`}>
    <Link to={`/emails?email=${email.id}`} className="group block">
      <span className="flex items-baseline justify-between gap-2">
        <span className="min-w-0 break-words text-[15px] font-semibold group-hover:underline">{email.subject || '(no subject)'}</span>
        <span className={`shrink-0 ${MUTED_CLASS}`}>{mailTime(email.received_at)}</span>
      </span>
      <span className={`block truncate ${MUTED_CLASS}`}>{senderName(email.sender)}</span>
      <span className="line-clamp-2 break-words text-sm">{email.snippet}</span>
    </Link>
    {children}
  </li>
);

const Group: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <section aria-label={label} className="mb-4">
    <h3 className={`mb-2 font-semibold ${MUTED_CLASS}`}>{label}</h3>
    <ul className="space-y-4">{children}</ul>
  </section>
);

/**
 * The chat message *Reply* sends: Janus answers with the mail's card and a draft on it. It names the mail
 * by its id only: a user's message is trusted text, and subject and sender are written by a stranger.
 */
const askForDraft = (email: Email): string => `Please draft a reply to email ${email.id}.`;

/** The mail that matters now: what waits for an answer first, then what is good to know. */
export const PanelMail: React.FC<{ onAsked: () => void }> = ({ onAsked }) => {
  const { sendText, isBusy } = useChatSession();
  const { data, isError } = useRelevantMail();
  const skip = useSkipMail();
  if (!data) {
    return isError ? (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">Your mail could not be loaded.</p>
    ) : (
      <p className={MUTED_CLASS}>Loading your mail…</p>
    );
  }
  const { needs_answer: waiting, good_to_know: important, other_count: others } = data;
  return (
    <>
      <h2 className="mb-2 text-base font-bold">Relevant mail</h2>
      {waiting.length + important.length === 0 && <p className={`mb-3 ${MUTED_CLASS}`}>Nothing needs you right now.</p>}
      {skip.isError && <p role="alert" className="mb-2 text-sm text-red-600 dark:text-red-400">That could not be saved. Please try again.</p>}
      {waiting.length > 0 && (
        <Group label="Needs your answer">
          {waiting.map((email) => (
            <MailRow key={email.id} email={email}>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  aria-label={`Reply to ${email.subject}`}
                  disabled={isBusy}
                  onClick={() => sendText(askForDraft(email)) && onAsked()}
                  className={`${BUTTON_CLASS} ${FIRST_CLASS}`}
                >
                  Reply
                </button>
                <button
                  type="button"
                  aria-label={`Skip ${email.subject}`}
                  disabled={skip.isPending}
                  onClick={() => skip.mutate(email.id)}
                  className={`${BUTTON_CLASS} ${SKIP_CLASS}`}
                >
                  Skip
                </button>
              </div>
            </MailRow>
          ))}
        </Group>
      )}
      {important.length > 0 && (
        <Group label="Good to know">
          {important.map((email) => (
            <MailRow key={email.id} email={email} />
          ))}
        </Group>
      )}
      <Link to="/emails" className={`inline-flex min-h-9 items-center gap-1 hover:underline ${MUTED_CLASS}`}>
        {others > 0 ? `${others} ${others === 1 ? 'other' : 'others'} in two days` : 'All mail'}
        <ChevronRight size={14} aria-hidden="true" />
      </Link>
    </>
  );
};
