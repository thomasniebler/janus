import type { Meta, StoryObj } from '@storybook/react';

import { chatThread } from '../../test/chatFixtures';
import { withQueryData } from '../../test/storybookQueryClient';
import { ThreadCloseQuestion } from './ThreadCloseQuestion';

const thread = chatThread({ state: 'approval', close_asked: true, todo: { id: 1, title: 'Book Vienna', done: true } });

const meta: Meta<typeof ThreadCloseQuestion> = {
  title: 'Features/ThreadCloseQuestion',
  component: ThreadCloseQuestion,
  args: { thread },
  decorators: [withQueryData()],
};

export default meta;
type Story = StoryObj<typeof ThreadCloseQuestion>;

export const WaitsForApproval: Story = {};

export const StillWorks: Story = { args: { thread: { ...thread, state: 'running' } } };

/** Away from the task, the question names it. */
export const NamesTheTask: Story = { args: { showTask: true } };
