import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { plannerApi } from '../../../api';
import { withOwlShell } from '../../../test/storybookOwlShell';
import { withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { runningCoach } from '../../../test/coachFixtures';
import { approvalItem, coachItem, conversationItem, suggestionItem } from '../waiting/waitingFixtures';
import { QuestionCard } from './QuestionCard';

const meta = {
  title: 'Features/Now/QuestionCard',
  component: QuestionCard,
  args: { questions: [suggestionItem(7, 'Sign the contract')], idle: { title: 'Nothing needs you.', detail: 'I will speak up when something comes in.' } },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>, withOwlShell(), withQueryData((queryClient) => queryClient.setQueryData(['coaches'], { coaches: [runningCoach], google_connected: false, drive_allowed: false }))],
} satisfies Meta<typeof QuestionCard>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Suggestion: Story = {};
/** An approval shows all it would do. More wait behind it, on the list. */
export const ApprovalWithMoreBehind: Story = { args: { questions: [approvalItem, suggestionItem(7, 'Sign the contract')] } };
/** Something Janus wrote: read it, or skip it from here. */
export const FromJanus: Story = { args: { questions: [conversationItem] } };
/** A coach's evening question, answered on the card. */
export const FromACoach: Story = { args: { questions: [coachItem] } };
export const Idle: Story = { args: { questions: [] } };
/** Press "Yes, add it" to see the error. */
export const AnswerFails: Story = {
  decorators: [withApiOverride(plannerApi, 'approveSuggestion', () => Promise.reject(new Error('offline')))],
};
