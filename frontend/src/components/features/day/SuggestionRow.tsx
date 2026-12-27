import React from 'react';

import { formatServerDateTime } from '../../../lib/serverTime';
import type { PlannerSuggestion } from '../../../types';
import { Button } from '../../ui/Button';

export type SuggestionAnswer = (suggestion: PlannerSuggestion, accept: boolean) => void;

const WHEN: Intl.DateTimeFormatOptions = { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' };

const KIND: Record<PlannerSuggestion['suggestion_type'], { label: string; yes: string }> = {
  task: { label: 'New task', yes: 'Add' },
  event: { label: 'New event', yes: 'Add' },
  task_update: { label: 'Change a task', yes: 'Accept' },
  event_update: { label: 'Change an event', yes: 'Accept' },
};

interface SuggestionRowProps {
  suggestion: PlannerSuggestion;
  onAnswer: SuggestionAnswer;
  disabled?: boolean;
  /** Title of the event it is shown under; the suggestion's own title is then only named when it differs. */
  eventTitle?: string;
}

/** Something Janus read in a mail or chat and offers to add to the plan or to change in it. */
export const SuggestionRow: React.FC<SuggestionRowProps> = ({ suggestion, onAnswer, disabled, eventTitle }) => {
  const { label, yes } = KIND[suggestion.suggestion_type];
  const title = suggestion.title?.trim() || 'Untitled';
  const when = formatServerDateTime(suggestion.start_time ?? suggestion.due_at, WHEN);
  const from = suggestion.source_email_sender ? `From a mail by ${suggestion.source_email_sender}` : null;
  const inEvent = eventTitle !== undefined;
  const headline = inEvent ? `New: ${[title === eventTitle ? null : title, when].filter(Boolean).join(', ') || label}` : title;
  return (
    <div
      role="group"
      aria-label={`Suggestion: ${title}`}
      className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-primary/10 px-3 py-2.5 uiv2:rounded-none uiv3:rounded-none uiv4:bg-v4-yellow/30"
    >
      <div className="min-w-[11rem] flex-1">
        <p className="break-words text-[15px] font-semibold">{headline}</p>
        <p className="text-[13px] text-gray-600 dark:text-gray-300">
          {[inEvent ? null : label, inEvent ? null : when, from, suggestion.reason].filter(Boolean).join(' · ')}
        </p>
      </div>
      <div className="flex gap-1.5">
        <Button size="sm" disabled={disabled} onClick={() => onAnswer(suggestion, true)} aria-label={`${yes}: ${title}`}>
          {yes}
        </Button>
        <Button size="sm" variant="ghost" disabled={disabled} onClick={() => onAnswer(suggestion, false)} aria-label={`Skip: ${title}`}>
          Skip
        </Button>
      </div>
    </div>
  );
};
