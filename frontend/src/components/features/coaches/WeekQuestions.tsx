import React from 'react';
import type { Coach, DayReport, WatchSleep } from '../../../lib/coachesApi';
import { ChoiceRow } from './ChoiceRow';
import { sleepText } from './coachText';

export interface WeekAnswers {
  sleep: NonNullable<DayReport['sleep']> | null;
  stress: NonNullable<DayReport['stress']> | null;
}

interface WeekQuestionsProps {
  /** Which of the two this kind of coach asks. */
  asks: Pick<Coach['definition'], 'asks_sleep' | 'asks_stress'>;
  /** What the watch recorded; with enough nights it answers the sleep question. */
  measured: WatchSleep | null;
  value: WeekAnswers;
  onChange: (value: WeekAnswers) => void;
}

const SLEEP = [['good', 'Good'], ['medium', 'So-so'], ['bad', 'Bad']] as const;
const STRESS = [['low', 'Low'], ['medium', 'Medium'], ['high', 'High']] as const;
const QUALITY: Record<NonNullable<DayReport['sleep']>, string> = { good: 'good', medium: 'so-so', bad: 'bad' };

/** Sleep and stress, asked once a week. */
export const WeekQuestions: React.FC<WeekQuestionsProps> = ({ asks, measured, value, onChange }) => (
  <>
    {!asks.asks_sleep ? null : measured?.quality ? (
      <p className="text-sm">
        <span className="font-semibold">Sleep this week: {QUALITY[measured.quality]}</span>
        <span className="block text-gray-500 dark:text-gray-400">{sleepText(measured)} · from Polar</span>
      </p>
    ) : (
      <ChoiceRow label="Sleep this week" options={SLEEP} value={value.sleep} onChange={(sleep) => onChange({ ...value, sleep })} />
    )}
    {asks.asks_stress && (
      <ChoiceRow label="Stress this week" options={STRESS} value={value.stress} onChange={(stress) => onChange({ ...value, stress })} />
    )}
  </>
);
