import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { plannerApi } from '../../../api';
import { withOwlShell } from '../../../test/storybookOwlShell';
import { withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { approvalQuestion, coachQuestion, conversationQuestion, suggestionQuestion } from './nowFixtures';
import { QuestionCard } from './QuestionCard';

const meta = {
  title: 'Features/Now/QuestionCard',
  component: QuestionCard,
  args: { questions: [suggestionQuestion], idle: { title: 'Nothing needs you.', detail: 'I will speak up when something comes in.' } },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>, withOwlShell(), withQueryData()],
} satisfies Meta<typeof QuestionCard>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Suggestion: Story = {};
/** Answered elsewhere: the card links there. More questions wait behind it. */
export const ApprovalWithMoreBehind: Story = { args: { questions: [approvalQuestion, suggestionQuestion] } };
/** Something Janus wrote: read it, or skip it from here. */
export const FromJanus: Story = { args: { questions: [conversationQuestion] } };
/** A coach's evening question, answered on the card. */
export const FromACoach: Story = { args: { questions: [coachQuestion] } };
export const Idle: Story = { args: { questions: [] } };
/** Press "Yes, add it" to see the error. */
export const AnswerFails: Story = {
  decorators: [withApiOverride(plannerApi, 'approveSuggestion', () => Promise.reject(new Error('offline')))],
};
