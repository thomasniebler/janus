import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { dashboardApi } from '../api';
import { DayBranch } from '../components/features/now/DayBranch';
import { ImportantMail } from '../components/features/now/ImportantMail';
import { QuestionCard } from '../components/features/now/QuestionCard';
import { dayAhead, useOpenTasks, useSchedule } from '../components/features/now/dayAhead';
import { shownMail, shownPlan } from '../components/features/now/shownItems';
import { useOwlStatus } from '../components/features/now/useOwlStatus';
import { useWaiting } from '../components/features/waiting/waitingQueries';
import { VacationBanner } from '../components/features/VacationBanner';
import { Owl } from '../components/ui/Owl';
import { SecretOwl } from '../components/ui/SecretOwl';
import { useDashboardPageContext } from '../hooks/pageContextSections';
import { DESKTOP_CHAT_MEDIA_QUERY, useMediaQuery } from '../hooks/useMediaQuery';

const HANGING = 4;
const UPRIGHT = 6;
const WIDGETS = [{ key: 'important_emails' }, { key: 'schedule' }, { key: 'tasks' }] as const;
const NO_PREFERENCES = new Map();

const linkClass = 'inline-flex min-h-11 items-center rounded-full bg-v4-surface-strong px-4 text-base font-semibold text-v4-ink hover:bg-v4-yellow';

const emptyDayText = (queries: Array<{ isError: boolean; isLoading: boolean }>): string | null => {
  if (queries.some((query) => query.isError)) return 'Your day could not be loaded.';
  return queries.some((query) => query.isLoading) ? null : 'Nothing else is planned.';
};

const idleQuestion = (isLoading: boolean, isDone: boolean) => {
  if (isLoading) return { title: 'One moment …', detail: 'I am checking what needs you.' };
  return {
    title: 'Nothing needs you.',
    detail: isDone ? 'Everything is done for today. I will keep watch.' : 'I will speak up when something comes in.',
  };
};

/** The owl's feet, gripping the branch below it. */
const Claws: React.FC = () => (
  <svg viewBox="0 0 200 40" className="absolute left-1/2 top-0 z-10 w-44 -translate-x-1/2 fill-v4-orange" aria-hidden="true">
    {[10, 34, 58, 122, 146, 170].map((x) => (
      <rect key={x} x={x} width={20} height={x === 34 || x === 146 ? 40 : 37} rx={10} />
    ))}
  </svg>
);

/**
 * UIv4's home page: one question at a time, the day ahead on the owl's branch, and the mail
 * that matters. The widget dashboard of the other shells stays at `/dashboard`.
 */
const NowPage: React.FC = () => {
  const isWide = useMediaQuery(DESKTOP_CHAT_MEDIA_QUERY);
  const owl = useOwlStatus();
  const { data: waiting, isLoading } = useWaiting();
  const scheduleQuery = useSchedule();
  const tasksQuery = useOpenTasks();
  const importantEmailsQuery = useQuery({
    queryKey: ['dashboard', 'important-emails'],
    queryFn: async () => (await dashboardApi.getImportantEmails()).data,
    refetchInterval: 30000,
  });
  const ahead = dayAhead(scheduleQuery.data ?? [], tasksQuery.data ?? [], owl.now);
  const items = ahead.slice(0, isWide ? HANGING : UPRIGHT);
  const shown = shownPlan(items, scheduleQuery.data, tasksQuery.data);
  useDashboardPageContext(WIDGETS, NO_PREFERENCES, {
    importantEmailsQuery: { data: shownMail(importantEmailsQuery.data) },
    scheduleQuery: { data: shown.events },
    tasksQuery: { data: shown.tasks },
    topicsQuery: {},
    whatsappMessagesQuery: {},
  });
  const emptyDay = emptyDayText([scheduleQuery, tasksQuery]);

  const question = <QuestionCard questions={waiting?.items ?? []} idle={idleQuestion(isLoading, owl.mood === 'happy')} />;
  const owlLabel = `Janus the owl: ${owl.line}`;
  const mail = <ImportantMail emails={importantEmailsQuery.data} isError={importantEmailsQuery.isError} />;
  const links = (
    <div className="flex flex-wrap gap-2">
      <Link to="/briefing" className={linkClass}>Morning briefing</Link>
      <Link to="/dashboard" className={linkClass}>All widgets</Link>
    </div>
  );
  const more = ahead.length > items.length && (
    <Link to="/day" className="inline-flex min-h-11 items-center text-base font-semibold underline underline-offset-4">
      {ahead.length - items.length} more in your plan
    </Link>
  );

  if (!isWide) {
    return (
      <div className="flex flex-1 flex-col">
        <SecretOwl mood={owl.mood} className="mx-auto -mb-16 mt-2 block w-[17rem] max-w-full">
          {(mood) => <Owl mood={mood} time={owl.now} count={owl.count} label={owlLabel} className="block w-full" />}
        </SecretOwl>
        <div className="relative flex-1 space-y-7 rounded-t-[44px] bg-v4-sheet px-6 pb-44 pt-7">
          {question}
          <VacationBanner />
          <section aria-label="Day" data-ui-section="schedule" className="space-y-3">
            {items.length > 0 ? <DayBranch items={items} variant="upright" /> : emptyDay && <p className="text-base">{emptyDay}</p>}
            {more}
          </section>
          {mail}
          {links}
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(15rem,25rem)_minmax(0,1fr)] items-start gap-6 px-10 pt-9">
        <div className="space-y-6 pb-8">
          {question}
          <VacationBanner />
        </div>
        <SecretOwl mood={owl.mood} className="block w-full self-end">
          {(mood) => <Owl mood={mood} time={owl.now} count={owl.count} label={owlLabel} className="block w-full" />}
        </SecretOwl>
        <div className="mb-8 space-y-4 rounded-[32px] bg-v4-sheet p-6">
          {mail}
          {links}
        </div>
      </div>
      <section aria-label="Day" data-ui-section="schedule" className="relative">
        <Claws />
        <svg viewBox="0 0 1280 60" preserveAspectRatio="none" className="-mt-3 block h-14 w-full fill-v4-ink" aria-hidden="true">
          <path d="M0 26Q300 0 640 20T1280 8V46Q960 60 640 52T0 60Z" />
        </svg>
        {items.length > 0 ? (
          <div className="-mt-1">
            <DayBranch items={items} variant="hanging" />
          </div>
        ) : (
          emptyDay && <p className="px-10 pt-6 text-center text-lg">{emptyDay}</p>
        )}
        {more && <div className="mt-3 text-center">{more}</div>}
      </section>
    </div>
  );
};

export default NowPage;
