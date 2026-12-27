import { formatServerDate, formatServerTime, parseServerDate } from './serverTime';

/** `Name <address>` without the address. */
export const senderName = (sender: string): string => sender.replace(/\s*<[^>]*>\s*$/, '').replace(/^"(.*)"$/, '$1') || sender;

/** When a mail came in: the time today, the date before. */
export const mailTime = (receivedAt: string | null): string | null => {
  const isToday = parseServerDate(receivedAt)?.toDateString() === new Date().toDateString();
  return isToday
    ? formatServerTime(receivedAt, { hour: '2-digit', minute: '2-digit' })
    : formatServerDate(receivedAt, { day: 'numeric', month: 'short' });
};
