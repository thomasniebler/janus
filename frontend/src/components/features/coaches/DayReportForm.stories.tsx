import type { Meta, StoryObj } from '@storybook/react';
import { practiceCoach, runningCoach } from '../../../test/coachFixtures';
import type { CoachActions } from './coachQuestions';
import { DayReportForm } from './DayReportForm';

const actions: CoachActions = { run: () => {}, running: undefined, done: undefined, error: null };

const meta = {
  title: 'Features/Coaches/DayReportForm',
  component: DayReportForm,
  args: { coach: runningCoach, day: '2027-03-04', planned: 45, isWeek: false, sleep: null, actions, onCancel: () => {}, cancelLabel: 'Skip' },
} satisfies Meta<typeof DayReportForm>;

export default meta;

type Story = StoryObj<typeof meta>;

/** A training day; the other questions follow once the first is answered. */
export const TrainingDay: Story = {};

/** The last day of the week also asks about sleep and stress. */
export const LastDayOfTheWeek: Story = { args: { isWeek: true } };

/** Nothing was planned on the last day, so only the weekly questions are left. */
export const OnlyTheWeek: Story = { args: { isWeek: true, planned: null } };

/** The owner reports a unit on a rest day. */
export const RestDay: Story = { args: { planned: null, cancelLabel: 'Cancel' } };

/** A kind of coach that asks neither how it felt nor about complaints, sleep or stress. */
export const AKindThatAsksLittle: Story = { args: { coach: practiceCoach, planned: 20, isWeek: true } };

export const SaveFailed: Story = { args: { actions: { ...actions, error: 'This week is already closed.' } } };
