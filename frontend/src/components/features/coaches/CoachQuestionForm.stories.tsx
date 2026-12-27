import type { Meta, StoryObj } from '@storybook/react';
import { runningCoach } from '../../../test/coachFixtures';
import { withQueryData } from '../../../test/storybookQueryClient';
import { CoachQuestionForm } from './CoachQuestionForm';

const meta = {
  title: 'Features/Coaches/CoachQuestionForm',
  component: CoachQuestionForm,
  decorators: [withQueryData()],
} satisfies Meta<typeof CoachQuestionForm>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Evening: Story = { args: { coach: runningCoach } };

/** While complaints hold the plan back, this is the only question. */
export const Complaints: Story = {
  args: { coach: { ...runningCoach, on_hold_since: '2027-03-02', question: { id: 12, day: '2027-03-04', kind: 'hold', planned: 45 } } },
};
