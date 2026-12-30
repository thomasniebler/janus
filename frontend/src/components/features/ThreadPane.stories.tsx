import { MemoryRouter } from 'react-router-dom';
import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { conversationApi } from '../../api';
import { delegatedTasksApi } from '../../lib/delegatedTasks';
import { chatThread, mainChat } from '../../test/chatFixtures';
import { neverResolving, withApiOverride, withFakeWebSocket, withQueryData } from '../../test/storybookQueryClient';
import { ThreadPane } from './ThreadPane';

const thread = chatThread({ brief: 'Find trains to Hamburg on January 9, arriving before noon.' });

const meta: Meta<typeof ThreadPane> = {
  title: 'Features/ThreadPane',
  component: ThreadPane,
  args: { userId: 1, threadId: thread.id, onClose: fn() },
  decorators: [
    (Story) => <MemoryRouter>{Story()}</MemoryRouter>,
    (Story) => (
      <div className="h-[36rem] max-w-lg">
        <Story />
      </div>
    ),
    withFakeWebSocket(),
    withQueryData((queryClient) => queryClient.setQueryData(['conversations'], [mainChat, thread])),
    withApiOverride(delegatedTasksApi, 'list', () => neverResolving()),
  ],
};

export default meta;
type Story = StoryObj<typeof ThreadPane>;

export const Loading: Story = { decorators: [withApiOverride(conversationApi, 'get', () => neverResolving())] };
