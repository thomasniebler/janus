import type { Urgency } from './types';

export const URGENCY_LABELS: Record<Urgency, string> = { low: 'Niedrig', normal: 'Normal', high: 'Hoch', critical: 'Kritisch' };

export const STATUS_LABELS: Record<string, string> = { Todo: 'offen', 'In Progress': 'in Arbeit', Done: 'erledigt' };

/** An error as text, without the "Error:" that `String` puts in front. */
export function errorText(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}
