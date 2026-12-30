import React, { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { plannerApi } from '../api';
import { DayAddForm } from '../components/features/day/DayAddForm';
import { DayGroupCard } from '../components/features/day/DayGroupCard';
import { DayMailCard } from '../components/features/day/DayMailCard';
import { DaySources } from '../components/features/day/DaySources';
import { SuggestionRow } from '../components/features/day/SuggestionRow';
import { planDays, splitSuggestions } from '../components/features/day/dayPlan';
import { ReadOnlyTasksNotice } from '../components/features/planner/ReadOnlyTasksNotice';
import { ReminderList } from '../components/features/planner/ReminderList';
import { PLAN_QUERY_KEYS, useDayEvents, useDayMail, useDaySuggestions, useDayTasks } from '../components/features/day/dayQueries';
import { ThreadCloseQuestion } from '../components/features/ThreadCloseQuestion';
import { conversationsQueryKey, useConversations } from '../components/features/janusConversations';
import { Card } from '../components/ui/Card';
import { useDayPageContext } from '../hooks/pageContextSections';
import { usePlannerItemDelete } from '../hooks/usePlannerItemDelete';
import { haveSeveralCalendars } from '../lib/eventCalendars';
import { haveSeveralOrigins } from '../lib/taskTree';
import type { PlannerSuggestion, Task } from '../types';

const MAILS_SHOWN = 5;

/** The current time, renewed every minute so the page turns over at midnight. */
const useNow = (): Date => {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(timer);
  }, []);
  return now;
};

/** What became of the last change: an error, or the ticked-off task with a way back. */
const Feedback: React.FC<{ hasFailed: boolean; done: Task | null; onUndo: (task: Task) => void }> = ({ hasFailed, done, onUndo }) => (
  <>
    {hasFailed && (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">That could not be saved. Please try again.</p>
    )}
    {done && (
      <p role="status" className="flex flex-wrap items-center gap-3 text-sm">
        <span>Done: {done.title}</span>
        <button type="button" className="font-semibold underline underline-offset-2" onClick={() => onUndo(done)}>
          Undo
        </button>
      </p>
    )}
  </>
);

/** The next days on one page: events and tasks by day, what Janus suggests, and the mail that matters. */
const DayPage: React.FC = () => {
  const queryClient = useQueryClient();
  const now = useNow();
  const events = useDayEvents(now);
  const tasks = useDayTasks();
  const suggestions = useDaySuggestions();
  const mail = useDayMail();
  const [done, setDone] = useState<Task | null>(null);

  const { data: conversations = [] } = useConversations();
  // A ticked task takes its thread along, or asks about it.
  const refresh = () => Promise.all([conversationsQueryKey, ...PLAN_QUERY_KEYS].map((queryKey) => queryClient.invalidateQueries({ queryKey })));
  const setStatus = useMutation({
    mutationFn: ({ task, status }: { task: Task; status: string }) => plannerApi.updateLocalTask(task.id, { status }),
    onSuccess: (_response, { task, status }) => {
      setDone(status === 'Done' ? task : null);
      return refresh();
    },
  });
  const answer = useMutation({
    mutationFn: ({ suggestion, accept }: { suggestion: PlannerSuggestion; accept: boolean }) =>
      accept ? plannerApi.approveSuggestion(suggestion.id) : plannerApi.dismissSuggestion(suggestion.id),
    onSuccess: refresh,
  });
  const { requestDelete, feedback } = usePlannerItemDelete(refresh);

  const plan = planDays(events.data ?? [], tasks.data ?? [], now);
  // An event over several days stands in several groups.
  const shownEvents = [...new Set(plan.groups.flatMap((group) => group.events))];
  const { forEvents, others } = splitSuggestions(suggestions.data ?? [], shownEvents);
  const shownMail = mail.data?.slice(0, MAILS_SHOWN);
  useDayPageContext(
    shownEvents,
    [...plan.groups.flatMap((group) => group.tasks), ...plan.undated],
    shownMail ?? []
  );

  const onAnswer = (suggestion: PlannerSuggestion, accept: boolean) => answer.mutate({ suggestion, accept });
  const onDone = (task: Task) => setStatus.mutate({ task, status: 'Done' });
  const showOrigin = haveSeveralOrigins(tasks.data);
  const showCalendars = haveSeveralCalendars(events.data);
  const isLoading = events.isLoading || tasks.isLoading;
  const hasFailed = events.isError || tasks.isError;

  return (
    <div className="space-y-5 animate-in fade-in duration-500">
      <h1 className="text-2xl md:text-3xl font-bold tracking-tight">Day</h1>
      <DayAddForm />
      <ReadOnlyTasksNotice />
      {feedback}
      <Feedback
        hasFailed={setStatus.isError || answer.isError}
        done={done}
        onUndo={(task) => setStatus.mutate({ task, status: task.status })}
      />
      {conversations.map((thread) => (
        <ThreadCloseQuestion key={thread.id} thread={thread} showTask />
      ))}

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-5">
          {others.length > 0 && (
            <Card className="px-5 py-4" role="region" aria-label="Suggestions">
              <h2 className="text-base font-bold">Shall I add this?</h2>
              {others.map((suggestion) => (
                <SuggestionRow key={suggestion.id} suggestion={suggestion} onAnswer={onAnswer} disabled={answer.isPending} />
              ))}
            </Card>
          )}
          {isLoading && <p className="text-sm text-gray-500 dark:text-gray-400">Loading your plan…</p>}
          {hasFailed && <p role="alert" className="text-sm text-red-600 dark:text-red-400">Your plan could not be loaded completely.</p>}
          {!isLoading &&
            plan.groups.map((group) => (
              <DayGroupCard
                key={group.key}
                group={group}
                emptyText={hasFailed ? undefined : 'Nothing planned.'}
                suggestions={forEvents}
                onAnswer={onAnswer}
                isAnswering={answer.isPending}
                showOrigin={showOrigin}
                showCalendars={showCalendars}
                onDone={onDone}
                onDelete={requestDelete}
              />
            ))}
        </div>
        <div className="min-w-0 space-y-5">
          <DayMailCard emails={shownMail} isError={mail.isError} />
          {plan.undated.length > 0 && (
            <DayGroupCard
              group={{ key: 'undated', label: 'No date', events: [], tasks: plan.undated }}
              showOrigin={showOrigin}
              onDone={onDone}
              onDelete={requestDelete}
            />
          )}
          <ReminderList
            frame={(list) => (
              <Card className="px-5 py-4" role="region" aria-label="Reminders">
                <h2 className="text-base font-bold">Reminders</h2>
                {list}
              </Card>
            )}
          />
          <DaySources />
        </div>
      </div>
    </div>
  );
};

export default DayPage;
