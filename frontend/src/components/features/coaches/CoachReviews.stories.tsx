import type { Meta, StoryObj } from '@storybook/react';
import { review, runningCoach, shortenedCoach } from '../../../test/coachFixtures';
import type { CoachActions } from './coachQuestions';
import { CoachReviews } from './CoachReviews';

const actions: CoachActions = { run: () => {}, running: undefined, done: undefined, error: null };

const meta = {
  title: 'Features/Coaches/CoachReviews',
  component: CoachReviews,
  args: { coach: runningCoach, actions },
} satisfies Meta<typeof CoachReviews>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Green: Story = {};

export const YellowWithEarlierWeeks: Story = { args: { coach: shortenedCoach } };

/** The coach may not shorten on its own, so it offers to. */
export const RedAsksFirst: Story = {
  args: { coach: { ...runningCoach, reviews: [{ ...review, light: 'red', reasons: ['complaints'], cut_percent: 50, cut_status: 'suggested' }] } },
};

export const NothingReported: Story = {
  args: { coach: { ...runningCoach, reviews: [{ ...review, light: 'unknown', actual: 0, units_done: 0 }] } },
};
