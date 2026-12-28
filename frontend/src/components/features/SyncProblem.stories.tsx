import type { Meta, StoryObj } from '@storybook/react';
import { SyncProblem } from './SyncProblem';

const meta = {
  title: 'Features/SyncProblem',
  component: SyncProblem,
  args: { source: 'Google Calendar', message: 'Google is busy right now. Janus tries again with the next sync.' },
} satisfies Meta<typeof SyncProblem>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Plain: Story = {};
export const ApiDisabled: Story = {
  args: {
    source: 'Google Tasks',
    message:
      'The Google Tasks API is not enabled. Enable it, wait a few minutes, then try again: https://console.cloud.google.com/apis/api/tasks.googleapis.com/overview?project=123456789012',
    onDismiss: () => undefined,
  },
};
