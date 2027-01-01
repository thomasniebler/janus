import type { Meta, StoryObj } from '@storybook/react';
import { guitarCoach, nextWeek, runningCoach, shortenedCoach, thisWeek, watchCoach } from '../../../test/coachFixtures';
import type { CoachActions } from './coachQuestions';
import { CoachWeekView } from './CoachWeekView';

const actions: CoachActions = { run: () => {}, running: undefined, done: undefined, error: null };

const meta = {
  title: 'Features/Coaches/CoachWeekView',
  component: CoachWeekView,
  args: { coach: runningCoach, week: thisWeek, title: 'This week', actions },
} satisfies Meta<typeof CoachWeekView>;

export default meta;

type Story = StoryObj<typeof meta>;

export const ThisWeek: Story = {};

/** Amounts from the watch say so. */
export const FromTheWatch: Story = { args: { coach: watchCoach, week: watchCoach.week ?? thisWeek } };

/** Shortened days show the old amount and their way back. */
export const Shortened: Story = { args: { coach: shortenedCoach, week: shortenedCoach.next_week ?? nextWeek, title: 'Next week' } };

/** Without fixed days, the number of units is what was lowered. */
export const FewerUnits: Story = { args: { coach: guitarCoach, week: guitarCoach.next_week ?? nextWeek, title: 'Next week' } };
