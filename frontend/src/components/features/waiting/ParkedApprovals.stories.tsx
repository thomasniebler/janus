import type { Meta, StoryObj } from '@storybook/react';

import { waitingApi } from '../../../lib/waitingApi';
import { withStillChat } from '../../../test/chatFixtures';
import { neverResolving, withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { ParkedApprovals } from './ParkedApprovals';
import { approvalItem, waitingList } from './waitingFixtures';

const meta = {
  title: 'Features/Waiting/ParkedApprovals',
  component: ParkedApprovals,
  decorators: [
    withStillChat({ activeConversationId: 30, messages: [] }),
    withQueryData((queryClient) => queryClient.setQueryData(['waiting'], waitingList([approvalItem]))),
  ],
} satisfies Meta<typeof ParkedApprovals>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Waiting: Story = {};
/** Press Approve: the answer is on its way. */
export const Answering: Story = { decorators: [withApiOverride(waitingApi, 'answerApproval', () => neverResolving())] };
