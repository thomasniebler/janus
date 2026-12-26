import React from 'react';
import { Link } from 'react-router-dom';

import type { Email } from '../../../types';
import { shownMail } from './shownItems';

/** The newest important mails, by sender and subject. */
export const ImportantMail: React.FC<{ emails: Email[] | undefined; isError: boolean }> = ({ emails, isError }) => (
  <section aria-label="Mail that matters" data-ui-section="important_emails">
    <h2 className="text-2xl font-semibold">Mail that matters</h2>
    {isError ? (
      <p className="mt-2 text-base text-accent">Your mail could not be loaded.</p>
    ) : emails?.length === 0 ? (
      <p className="mt-2 text-base">No important mail right now.</p>
    ) : (
      <ul className="mt-2 -mx-3">
        {shownMail(emails).map((email) => (
          <li key={email.id} data-ui-item={`email:${email.id}`}>
            <Link to={`/emails?email=${email.id}`} className="block rounded-2xl px-3 py-2 hover:bg-v4-ink/10">
              <span className="block truncate text-[17px] font-semibold">{email.sender}</span>
              <span className="block truncate text-base">{email.subject || '(no subject)'}</span>
            </Link>
          </li>
        ))}
      </ul>
    )}
  </section>
);
