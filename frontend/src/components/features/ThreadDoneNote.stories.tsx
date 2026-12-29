import type { Meta, StoryObj } from '@storybook/react';

import { chatThread } from '../../test/chatFixtures';
import { withQueryData } from '../../test/storybookQueryClient';
import { ThreadDoneNote } from './ThreadDoneNote';

const thread = chatThread({ state: 'done', done_at: '2026-12-26T10:00:00Z', done_by_janus: true });

const meta: Meta<typeof ThreadDoneNote> = {
  title: 'Features/ThreadDoneNote',
  component: ThreadDoneNote,
  args: { thread, title: 'Train to Hamburg' },
  decorators: [withQueryData()],
};

export default meta;
type Story = StoryObj<typeof ThreadDoneNote>;

export const Done: Story = {};

export const WithItsTask: Story = { args: { thread: { ...thread, todo: { id: 1, title: 'Book the train', done: true } } } };
