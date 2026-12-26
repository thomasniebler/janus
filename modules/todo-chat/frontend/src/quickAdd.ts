import { findDay } from './dates';
import type { Urgency } from './types';

export type QuickTask = { title: string; day: Date | null; urgency: Urgency };

const URGENCIES: Record<string, Urgency> = { hoch: 'high', high: 'high', normal: 'normal', niedrig: 'low', low: 'low' };

/** Reads day and urgency out of one line: "Zahnarzt morgen !hoch". */
export function parseQuickTask(line: string, today: Date, withDay = true): QuickTask {
  let urgency: Urgency = 'normal';
  let rest = line.replace(/(^|\s)!(hoch|high|normal|niedrig|low)(?=$|\s)/i, (_match, space: string, name: string) => {
    urgency = URGENCIES[name.toLowerCase()];
    return space;
  });
  const found = withDay ? findDay(rest, today) : null;
  if (found) rest = rest.slice(0, found.start) + rest.slice(found.end);
  const title = rest.replace(/\s+/g, ' ').replace(/\s+([,;](?=\s|$))/g, '$1').replace(/^[\s,;]+|[\s,;]+$/g, '');
  if (!title) return { title: line.trim(), day: null, urgency: 'normal' };
  return { title, day: found?.day ?? null, urgency };
}
