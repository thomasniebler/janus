import { useContext } from 'react';

import { ChatSessionContext } from '../../../contexts/chatSession';
import { useNow } from '../../../hooks/useNow';
import { useVacation } from '../../../hooks/useVacation';
import type { OwlMood } from '../../ui/Owl';
import { useWaiting } from '../waiting/waitingQueries';
import { hasMoreToday, isDayFull, useOpenTasks, useSchedule } from './dayAhead';

export interface OwlStatus {
  mood: OwlMood;
  /** One short sentence that says in words what the owl shows. */
  line: string;
  /** How many things wait for the user. */
  count: number;
  now: Date;
}

interface OwlSignals {
  isBusy: boolean;
  isError: boolean;
  approvalWaiting: boolean;
  onVacation: boolean;
  dayFull: boolean;
  /** False until the questions, the schedule and the tasks have loaded. */
  isKnown: boolean;
  count: number;
  moreToday: boolean;
}

const waiting = (count: number) => (count === 1 ? '1 thing needs you' : `${count} things need you`);

/** Picks the mood, the most pressing reason first. */
export const owlMood = (signals: OwlSignals): Pick<OwlStatus, 'mood' | 'line'> => {
  if (signals.approvalWaiting) return { mood: 'alert', line: waiting(signals.count) };
  if (signals.isBusy) return { mood: 'thinking', line: 'Let me think …' };
  if (signals.isError) return { mood: 'sick', line: 'I cannot reach your planner' };
  if (signals.onVacation) return { mood: 'asleep', line: 'Vacation mode is on' };
  if (!signals.isKnown) return { mood: 'awake', line: 'One moment …' };
  if (signals.dayFull) {
    return { mood: 'ruffled', line: signals.count > 0 ? `Full day, and ${waiting(signals.count)}` : 'Your day is very full' };
  }
  if (signals.count > 0) return { mood: 'awake', line: waiting(signals.count) };
  return signals.moreToday ? { mood: 'awake', line: 'Nothing needs you' } : { mood: 'happy', line: 'All done for today' };
};

/** What the owl shows right now, from the same data the pages use. */
export const useOwlStatus = (): OwlStatus => {
  const now = useNow();
  // Optional, so that a story or test can render a shell without a chat session.
  const chat = useContext(ChatSessionContext);
  const { data, isError, isLoading } = useWaiting();
  const items = data?.items ?? [];
  const schedule = useSchedule();
  const tasks = useOpenTasks();
  const { status: vacation } = useVacation();
  const events = schedule.data ?? [];
  return {
    ...owlMood({
      isBusy: chat?.isBusy ?? false,
      isError: isError || schedule.isError || tasks.isError,
      approvalWaiting: items.some((item) => item.kind === 'approval'),
      onVacation: vacation?.current?.phase === 'active',
      dayFull: isDayFull(events),
      isKnown: !isLoading && !schedule.isLoading && !tasks.isLoading,
      count: items.length,
      moreToday: hasMoreToday(events, tasks.data ?? [], now),
    }),
    count: items.length,
    now,
  };
};
