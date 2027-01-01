import React from 'react';

import { formatServerDateTime } from '../../../lib/serverTime';
import type { WhatsAppMessage } from '../../../types';
import { Card } from '../../ui/Card';

const senderOf = (message: WhatsAppMessage): string =>
  message.direction === 'outgoing' ? 'You' : message.sender_display_name || message.sender_identifier || 'Unknown sender';

const timeOf = (message: WhatsAppMessage): string | null =>
  formatServerDateTime(message.provider_timestamp, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });

/** The newest WhatsApp messages, newest first; absent while there are none. */
export const DayWhatsAppCard: React.FC<{ messages: WhatsAppMessage[] | undefined }> = ({ messages }) => {
  if (!messages?.length) return null;
  return (
    <Card className="px-5 py-4" role="region" aria-label="WhatsApp">
      <h2 className="text-base font-bold">WhatsApp</h2>
      <ul className="mt-1">
        {messages.map((message) => (
          <li key={message.id} className="py-2">
            <span className="flex gap-3">
              <span className="min-w-0 flex-1 truncate text-[15px] font-semibold">
                {senderOf(message)}
                {message.priority === 'important' && <span className="ml-2 text-[13px] font-normal text-accent">important</span>}
              </span>
              <span className="shrink-0 text-[13px] text-gray-500 dark:text-gray-400">{timeOf(message)}</span>
            </span>
            <span className="block break-words text-[13px] text-gray-600 dark:text-gray-300">{message.snippet}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
};
