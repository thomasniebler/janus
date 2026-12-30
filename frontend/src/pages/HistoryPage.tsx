import React, { useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';

import { HistoryTimeline } from '../components/features/history/HistoryTimeline';
import { RANGES, useHistorySettings, useTimeline } from '../components/features/history/timelineLayout';

const CHIP = 'rounded-full border px-3 py-0.5 text-xs';
const chip = (isOn: boolean) =>
  `${CHIP} ${isOn ? 'border-current font-semibold' : 'border-gray-500/30 text-gray-500 dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted'}`;

/** The history timeline: topics as bars over time with their decisions. Read-only, and off until switched on. */
const HistoryPage: React.FC = () => {
  const { query: settings } = useHistorySettings();
  const [days, setDays] = useState<number>(90);
  const [showsDecisions, setShowsDecisions] = useState(true);
  const [openOnly, setOpenOnly] = useState(false);
  const isOn = settings.data?.enabled === true;
  const { data, isLoading, isError } = useTimeline(days, isOn);

  return (
    <div className="mx-auto w-full max-w-5xl space-y-3">
      <header>
        <h1 className="text-xl font-bold md:text-2xl">History</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted">
          What you and Janus worked on, and what was decided. Read-only.
        </p>
      </header>
      {settings.data && !isOn && (
        <p>
          The History page is switched off. Switch it on under{' '}
          <Link to="/settings?tab=appearance" className="underline underline-offset-4">
            Settings → Appearance
          </Link>
          .
        </p>
      )}
      {isOn && (
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" aria-pressed={showsDecisions} onClick={() => setShowsDecisions(!showsDecisions)} className={chip(showsDecisions)}>
            Decisions
          </button>
          <button type="button" aria-pressed={openOnly} onClick={() => setOpenOnly(!openOnly)} className={chip(openOnly)}>
            Open only
          </button>
          <span className="flex-1" />
          <div role="group" aria-label="Time shown" className="flex gap-2">
            {RANGES.map((range) => (
              <button key={range.days} type="button" aria-pressed={days === range.days} onClick={() => setDays(range.days)} className={chip(days === range.days)}>
                {range.name}
              </button>
            ))}
          </div>
        </div>
      )}
      {isOn && isLoading && <RefreshCw role="status" aria-label="Loading the history" className="mx-auto animate-spin" />}
      {isOn && isError && (
        <p role="alert" className="text-red-600 dark:text-red-400">
          The history could not be loaded.
        </p>
      )}
      {isOn && data && <HistoryTimeline topics={data.topics} days={days} filter={{ decisions: showsDecisions, openOnly }} />}
    </div>
  );
};

export default HistoryPage;
