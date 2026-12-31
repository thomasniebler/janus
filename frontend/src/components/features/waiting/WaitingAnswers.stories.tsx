import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { waitingApi } from '../../../lib/waitingApi';
import { withStillChat } from '../../../test/chatFixtures';
import { runningCoach } from '../../../test/coachFixtures';
import { withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { WaitingAnswers } from './WaitingAnswers';
import { approvalItem, automationItem, coachItem, conversationItem, mailItem, peerItem, questionItem, suggestionItem } from './waitingFixtures';

const meta = {
  title: 'Features/Waiting/WaitingAnswers',
  component: WaitingAnswers,
  args: { item: approvalItem },
  decorators: [
    (Story) => <MemoryRouter><Story /></MemoryRouter>,
    withStillChat(),
    withQueryData((queryClient) => queryClient.setQueryData(['coaches'], { coaches: [runningCoach], google_connected: false, drive_allowed: false })),
  ],
} satisfies Meta<typeof WaitingAnswers>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Approval: Story = {};
export const Question: Story = { args: { item: questionItem } };
export const Mail: Story = { args: { item: mailItem } };
export const Suggestion: Story = { args: { item: suggestionItem(7, 'Sign the contract') } };
export const Coach: Story = { args: { item: coachItem } };
export const FromJanus: Story = { args: { item: conversationItem } };
export const Automation: Story = { args: { item: automationItem } };
/** Another agent's question is only answered where the whole answer stands. */
export const OtherAgent: Story = { args: { item: peerItem } };
/** Press an answer to see the error. */
export const AnswerFails: Story = {
  decorators: [withApiOverride(waitingApi, 'answerApproval', () => Promise.reject(new Error('offline')))],
};
