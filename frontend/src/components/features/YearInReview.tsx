import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { CalendarDays, CheckCircle2, ChevronLeft, ChevronRight, History, Mail, RefreshCw } from 'lucide-react';
import { formatServerDate } from '../../lib/serverTime';
import { buildTopicDetailPath } from '../../lib/topicNavigation';
import { yearReviewApi, type YearReviewTheme } from '../../lib/yearReviewApi';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { VIZ_STYLE } from './stats/DailyBarChart';
import { StatTile } from './stats/StatTile';
import { browserTimezone } from './triggers/triggerDefinitionQueries';

/** Themes in the overview before "Show all". */
const THEMES_SHOWN = 10;

/** Keeps the topic names in view while the months scroll; opaque, in each shell's card color. */
const STICKY = 'sticky left-0 z-10 bg-[#040d28] uiv2:bg-[#0a1016] uiv3:bg-[#130a07]';

const KINDS = {
  mail: { label: 'Mail', icon: Mail },
  task: { label: 'Task done', icon: CheckCircle2 },
  event: { label: 'Event', icon: CalendarDays },
} as const;

const themeKey = (theme: YearReviewTheme): string => String(theme.topic_id ?? 'other');
const themeTitle = (theme: YearReviewTheme): string => theme.title ?? 'Without a topic';
const plural = (count: number, noun: string): string => `${count} ${noun}${count === 1 ? '' : 's'}`;
const monthName = (month: number, style: 'short' | 'long'): string =>
  new Date(2000, month - 1, 1).toLocaleDateString(undefined, { month: style });

const themeCounts = (theme: YearReviewTheme): string =>
  [
    theme.mail > 0 && plural(theme.mail, 'email'),
    theme.tasks > 0 && plural(theme.tasks, 'finished task'),
    theme.events > 0 && plural(theme.events, 'event'),
  ]
    .filter(Boolean)
    .join(' · ');

interface OverviewProps {
  themes: YearReviewTheme[];
  selected: string;
  onSelect: (key: string) => void;
}

/** Themes against months: the darker a cell, the busier the month. Every cell also shows its number. */
const ThemeOverview: React.FC<OverviewProps> = ({ themes, selected, onSelect }) => {
  const [showAll, setShowAll] = useState(false);
  const max = Math.max(1, ...themes.flatMap((theme) => theme.months.map((month) => month.count)));
  const shown = showAll ? themes : themes.slice(0, THEMES_SHOWN);

  return (
    <Card>
      <CardHeader>
        <h3 className="font-bold">Topics through the year</h3>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Emails, finished tasks and events per month. Select a topic to see its timeline.
        </p>
      </CardHeader>
      <CardContent className="space-y-3 px-4">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[30rem] table-fixed border-separate border-spacing-0.5 text-xs">
            <thead>
              <tr className="text-gray-500 dark:text-gray-400">
                <th scope="col" className={`w-32 text-left font-semibold xl:w-48 ${STICKY}`}>Topic</th>
                {themes[0].months.map(({ month }) => (
                  <th key={month} scope="col" className="text-[10px] font-semibold">{monthName(month, 'short')}</th>
                ))}
                <th scope="col" className="w-10 text-right font-semibold">Total</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((theme) => {
                const key = themeKey(theme);
                return (
                  <tr key={key}>
                    <th scope="row" className={`text-left font-normal ${STICKY}`}>
                      <button
                        type="button"
                        aria-pressed={key === selected}
                        title={themeTitle(theme)}
                        onClick={() => onSelect(key)}
                        className={`w-full truncate rounded px-2 py-1.5 text-left text-sm hover:text-primary ${
                          key === selected ? 'bg-primary/10 font-bold text-primary' : ''
                        }`}
                      >
                        {themeTitle(theme)}
                      </button>
                    </th>
                    {theme.months.map(({ month, count }) => (
                      <td
                        key={month}
                        className="rounded text-center tabular-nums"
                        style={{
                          background: count
                            ? `color-mix(in srgb, var(--viz-1) ${Math.round(12 + (count / max) * 38)}%, transparent)`
                            : 'color-mix(in srgb, var(--viz-neutral) 8%, transparent)',
                        }}
                      >
                        {count > 0 ? count : <span className="sr-only">0</span>}
                      </td>
                    ))}
                    <td className="text-right font-semibold tabular-nums">{theme.total}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {themes.length > THEMES_SHOWN && (
          <Button variant="ghost" size="sm" onClick={() => setShowAll(!showAll)}>
            {showAll ? 'Show fewer topics' : `Show all ${themes.length} topics`}
          </Button>
        )}
      </CardContent>
    </Card>
  );
};

/** One theme's months, oldest first, each with its most telling entries. */
const ThemeTimeline: React.FC<{ theme: YearReviewTheme }> = ({ theme }) => (
  <Card>
    <CardHeader className="space-y-2">
      <h3 className="text-lg font-bold">
        {theme.topic_id === null ? (
          themeTitle(theme)
        ) : (
          <Link to={buildTopicDetailPath(theme.topic_id)} className="hover:text-primary hover:underline">
            {themeTitle(theme)}
          </Link>
        )}
      </h3>
      {theme.summary && <p className="text-sm text-gray-600 dark:text-gray-300">{theme.summary}</p>}
      <p className="text-xs text-gray-500 dark:text-gray-400">{themeCounts(theme)}</p>
      {theme.subtopics.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Subtopics">
          {theme.subtopics.map((subtopic) => (
            <li key={subtopic.topic_id}>
              <Link to={buildTopicDetailPath(subtopic.topic_id)}>
                <Badge variant="primary">{subtopic.title} · {subtopic.total}</Badge>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </CardHeader>
    <CardContent>
      <ol className="space-y-6 border-l-2 border-gray-200 pl-5 dark:border-gray-700" aria-label={`${themeTitle(theme)} timeline`}>
        {theme.months
          .filter((month) => month.count > 0)
          .map(({ month, count, moments }) => (
            <li key={month} className="relative">
              <span aria-hidden="true" className="absolute -left-[27px] top-1 h-3 w-3 rounded-full bg-primary" />
              <h4 className="font-semibold">{monthName(month, 'long')}</h4>
              <ul className="mt-2 space-y-1.5">
                {moments.map((moment, index) => {
                  const { label, icon: Icon } = KINDS[moment.kind];
                  return (
                    <li key={index} className="flex items-start gap-2 text-sm">
                      <Icon size={15} role="img" aria-label={label} className="mt-0.5 shrink-0 text-gray-500 dark:text-gray-400" />
                      <time dateTime={moment.date} className="w-14 shrink-0 text-gray-500 tabular-nums dark:text-gray-400">
                        {formatServerDate(moment.date, { day: 'numeric', month: 'short' })}
                      </time>
                      <span className="min-w-0 break-words">{moment.title || '(no subject)'}</span>
                      {moment.important && <Badge variant="warning">Important</Badge>}
                    </li>
                  );
                })}
              </ul>
              {count > moments.length && (
                <p className="mt-1.5 text-xs text-gray-500 dark:text-gray-400">and {count - moments.length} more</p>
              )}
            </li>
          ))}
      </ol>
    </CardContent>
  </Card>
);

/** Memory & Knowledge → Year in Review: the user's year, grouped by topic. */
export const YearInReview: React.FC = () => {
  const [requestedYear, setRequestedYear] = useState<number | undefined>(undefined);
  const [selected, setSelected] = useState<string | null>(null);
  const timezone = browserTimezone();
  const { data, isLoading, isError, isFetching } = useQuery({
    queryKey: ['year-review', requestedYear ?? 'current', timezone],
    queryFn: async () => (await yearReviewApi.get(requestedYear, timezone)).data,
    placeholderData: keepPreviousData,
  });

  if (isLoading) return <RefreshCw className="animate-spin text-primary" aria-label="Loading the year" />;
  // A failed year switch keeps no placeholder, so the way back to the current year must stay reachable.
  if (isError || !data) {
    return (
      <div className="space-y-3">
        <p role="alert" className="text-sm text-red-500">The year in review is unavailable right now.</p>
        {requestedYear !== undefined && (
          <Button variant="outline" size="sm" onClick={() => setRequestedYear(undefined)}>Back to this year</Button>
        )}
      </div>
    );
  }

  const { year, available_years: years, totals, themes } = data;
  // The same topic stays selected across years while it has activity there.
  const theme = themes.find((candidate) => themeKey(candidate) === selected) ?? themes[0];

  return (
    <div className="stats-viz space-y-6">
      <style>{VIZ_STYLE}</style>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold">
            <History size={22} className="text-primary" /> {year} in review
          </h2>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            Your year grouped by topic, from data Janus already has. No model is called.
          </p>
        </div>
        <div className="flex items-center gap-2" role="group" aria-label="Year">
          {isFetching && <RefreshCw size={14} className="animate-spin text-primary" aria-label="Refreshing" />}
          <Button
            variant="outline"
            size="sm"
            aria-label="Previous year"
            disabled={!years.includes(year - 1)}
            onClick={() => setRequestedYear(year - 1)}
          >
            <ChevronLeft size={16} />
          </Button>
          <span className="font-semibold tabular-nums">{year}</span>
          <Button
            variant="outline"
            size="sm"
            aria-label="Next year"
            disabled={!years.includes(year + 1)}
            onClick={() => setRequestedYear(year + 1)}
          >
            <ChevronRight size={16} />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Emails" value={totals.mail} detail={`${totals.important_mail} important`} />
        <StatTile label="Tasks done" value={totals.tasks_done} detail={plural(totals.events, 'event')} />
        <StatTile label="New topics" value={totals.new_topics} detail={`${plural(totals.new_facts, 'new memory fact')}`} />
        <StatTile label="Chats" value={totals.conversations} detail="started by you" />
      </div>

      {theme ? (
        <>
          <ThemeOverview themes={themes} selected={themeKey(theme)} onSelect={setSelected} />
          <ThemeTimeline theme={theme} />
        </>
      ) : (
        <Card className="p-6">
          <p className="text-sm text-gray-600 dark:text-gray-300">
            Nothing to show for {year} yet. The timeline fills up as Janus links your mail to topics and you finish
            planner tasks.
          </p>
        </Card>
      )}
    </div>
  );
};
