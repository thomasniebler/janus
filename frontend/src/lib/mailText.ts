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

const DAY_MS = 24 * 60 * 60 * 1000;

/** "3 days" since a stored UTC time that may come without a zone. */
export const daysSince = (sentAt: string, now: Date): string => {
  const sent = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(sentAt) ? sentAt : `${sentAt}Z`);
  const days = Math.max(1, Math.floor((now.getTime() - sent.getTime()) / DAY_MS));
  return days === 1 ? '1 day' : `${days} days`;
};
