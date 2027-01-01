import React from 'react';
import { Link } from 'react-router-dom';

import { daysSince, mailTime, senderName } from '../../../lib/mailText';
import type { WaitingMail } from '../../../lib/waitingMailApi';
import { Card } from '../../ui/Card';

const quietButton = 'min-h-9 shrink-0 rounded-lg px-2 text-[13px] text-gray-600 hover:bg-gray-500/10 disabled:opacity-50 dark:text-gray-300';

interface DayWaitingCardProps {
  waiting: WaitingMail | undefined;
  /** The answer to a mail is no longer owed. */
  onSkip: (emailId: number) => void;
  /** No answer to a sent mail is expected any more. */
  onStopWaiting: (sentId: number) => void;
  disabled?: boolean;
  now?: Date;
}

/** Who waits for whom in the mail; absent while nobody waits. */
export const DayWaitingCard: React.FC<DayWaitingCardProps> = ({ waiting, onSkip, onStopWaiting, disabled, now = new Date() }) => {
  if (!waiting || (waiting.for_me.length === 0 && waiting.for_them.length === 0)) return null;
  return (
    <Card className="px-5 py-4" role="region" aria-label="Waiting for an answer">
      <h2 className="text-base font-bold">Waiting for an answer</h2>
      {waiting.for_me.length > 0 && (
        <>
          <h3 className="mt-2 text-[13px] font-semibold text-gray-500 dark:text-gray-400">You owe an answer</h3>
          <ul aria-label="You owe an answer">
            {waiting.for_me.map((email) => (
              <li key={email.id} className="flex items-center gap-2" data-ui-item={`email:${email.id}`}>
                <Link to={`/emails?email=${email.id}`} className="-mx-2 flex min-w-0 flex-1 gap-3 rounded-lg px-2 py-2 hover:bg-gray-500/10">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-semibold">{email.subject || '(no subject)'}</span>
                    <span className="block truncate text-[13px] text-gray-500 dark:text-gray-400">
                      {senderName(email.sender)} · {mailTime(email.received_at)}
                    </span>
                  </span>
                </Link>
                <button type="button" className={quietButton} disabled={disabled} onClick={() => onSkip(email.id)} aria-label={`Skip ${email.subject}`}>
                  Skip
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {waiting.for_them.length > 0 && (
        <>
          <h3 className="mt-2 text-[13px] font-semibold text-gray-500 dark:text-gray-400">No answer yet</h3>
          <ul aria-label="No answer yet">
            {waiting.for_them.map((mail) => (
              <li key={mail.id} className="flex items-center gap-2 py-2">
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[15px] font-semibold">{mail.subject || '(no subject)'}</span>
                  <span className="block truncate text-[13px] text-gray-500 dark:text-gray-400">
                    To {mail.recipients || 'nobody'} · {daysSince(mail.sent_at, now)} ago
                  </span>
                  {mail.snippet && <span className="block truncate text-[13px] text-gray-600 dark:text-gray-300">{mail.snippet}</span>}
                </span>
                <button type="button" className={quietButton} disabled={disabled} onClick={() => onStopWaiting(mail.id)} aria-label={`Stop waiting for ${mail.subject}`}>
                  Stop waiting
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
};
