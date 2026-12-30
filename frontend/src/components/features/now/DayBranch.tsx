import React from 'react';

import { EventCalendarName } from '../planner/EventCalendarName';
import type { DayAheadItem } from './dayAhead';

const TONES: Record<DayAheadItem['tone'], string> = {
  event: 'bg-v4-yellow',
  task: 'bg-v4-sheet',
  overdue: 'bg-v4-peach',
};

interface DayBranchProps {
  items: DayAheadItem[];
  /** `hanging`: tags under the branch the owl sits on. `upright`: a list along a vertical branch. */
  variant: 'hanging' | 'upright';
}

/** The day ahead, hung from the owl's branch. */
export const DayBranch: React.FC<DayBranchProps> = ({ items, variant }) => {
  if (variant === 'upright') {
    return (
      <ol aria-label="Your day ahead" className="relative space-y-2.5 pl-10">
        <span aria-hidden="true" className="absolute bottom-6 left-1 top-0 w-2 rounded-full bg-v4-ink" />
        {items.map((item) => (
          <li key={item.key} data-ui-item={item.uiItem} className={`relative rounded-[22px] px-4 py-2.5 ${item.tone === 'task' ? 'bg-v4-surface-strong' : TONES[item.tone]}`}>
            <span aria-hidden="true" className="absolute -left-8 top-7 h-[5px] w-8 bg-v4-ink" />
            <span className="block text-lg font-semibold">{item.when}</span>
            <span className="block text-base leading-snug [overflow-wrap:anywhere]">{item.title}</span>
            {item.inCalendar && <EventCalendarName event={item.inCalendar} className="text-sm" />}
          </li>
        ))}
      </ol>
    );
  }
  return (
    <ol aria-label="Your day ahead" className="grid grid-cols-4 gap-6 px-6">
      {items.map((item, index) => (
        <li key={item.key} data-ui-item={item.uiItem} className="flex flex-col items-center">
          <span aria-hidden="true" className={`w-1 bg-v4-ink ${index % 2 ? 'h-16' : 'h-8'}`} />
          <span className={`block w-full max-w-52 rounded-[26px] px-4 py-3 text-center ${TONES[item.tone]}`}>
            <span className="block text-2xl font-semibold">{item.when}</span>
            <span className="line-clamp-2 text-base leading-snug [overflow-wrap:anywhere]">{item.title}</span>
            {item.inCalendar && <EventCalendarName event={item.inCalendar} className="text-sm" />}
          </span>
        </li>
      ))}
    </ol>
  );
};
