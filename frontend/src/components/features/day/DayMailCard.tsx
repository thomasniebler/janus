import React from 'react';
import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router-dom';

import { formatServerDate, formatServerTime, parseServerDate } from '../../../lib/serverTime';
import type { Email } from '../../../types';
import { Card } from '../../ui/Card';

/** `Name <address>` without the address. */
const senderName = (sender: string): string => sender.replace(/\s*<[^>]*>\s*$/, '') || sender;

const received = (email: Email): string | null => {
  const isToday = parseServerDate(email.received_at)?.toDateString() === new Date().toDateString();
  return isToday
    ? formatServerTime(email.received_at, { hour: '2-digit', minute: '2-digit' })
    : formatServerDate(email.received_at, { day: 'numeric', month: 'short' });
};

/** The newest important mails, and the way to all of them. */
export const DayMailCard: React.FC<{ emails: Email[] | undefined; isError: boolean }> = ({ emails, isError }) => (
  <Card className="px-5 py-4" role="region" aria-label="Mail that matters">
    <h2 className="text-base font-bold">Mail that matters</h2>
    {isError && <p className="mt-1 text-sm text-accent">Your mail could not be loaded.</p>}
    {!isError && emails?.length === 0 && <p className="mt-1 text-[13px] text-gray-500 dark:text-gray-400">No important mail right now.</p>}
    <ul className="mt-1">
      {(emails ?? []).map((email) => (
        <li key={email.id} data-ui-item={`email:${email.id}`}>
          <Link to={`/emails?email=${email.id}`} className="-mx-2 flex gap-3 rounded-lg px-2 py-2 hover:bg-gray-500/10">
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[15px] font-semibold">{email.subject || '(no subject)'}</span>
              <span className="block truncate text-[13px] text-gray-500 dark:text-gray-400">{senderName(email.sender)}</span>
            </span>
            <span className="shrink-0 text-[13px] text-gray-500 dark:text-gray-400">{received(email)}</span>
          </Link>
        </li>
      ))}
    </ul>
    <Link to="/emails" className="mt-1 inline-flex min-h-9 items-center gap-1 text-sm text-gray-600 hover:underline dark:text-gray-300">
      All mail <ChevronRight size={14} aria-hidden="true" />
    </Link>
  </Card>
);
