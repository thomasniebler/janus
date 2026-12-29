import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { chatThread, questionRow, threadReport } from '../../test/chatFixtures';
import { JanusPost } from './JanusPost';

const thread = chatThread({ title: 'Electricity bill', origin: 'janus', unread: true });

const meta: Meta<typeof JanusPost> = {
  title: 'Features/JanusPost',
  component: JanusPost,
  args: { thread, title: 'Electricity bill', report: threadReport(), onOpen: fn() },
  decorators: [
    (Story) => (
      <div className="max-w-xl">
        <Story />
      </div>
    ),
  ],
};

export default meta;
type Story = StoryObj<typeof JanusPost>;

/** A result, or something Janus only wants to say. */
export const News: Story = {
  play: async ({ args, canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Open thread Electricity bill' }));
    await expect(args.onOpen).toHaveBeenCalled();
  },
};

/** Janus asks; the likely answers are buttons, and Skip is always there. */
export const Question: Story = {
  args: { report: threadReport({ ui_blocks: [questionRow()] }) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('button', { name: 'Yes, paid' })).toBeEnabled();
    await expect(canvas.getByRole('button', { name: 'Skip' })).toBeEnabled();
  },
};

/** Open beside the main chat, where the buttons are then. */
export const OpenBeside: Story = { args: { isOpen: true, report: threadReport({ ui_blocks: [questionRow()] }) } };

/** Answered: Janus works on it in the thread. */
export const AnsweredAndWorking: Story = {
  args: {
    thread: { ...thread, unread: false, state: 'running' },
    report: threadReport({
      ui_blocks: [questionRow({ answer: 'Remind me on Thursday', answered_at: '2026-12-26T09:06:00Z' })],
    }),
  },
};

export const Skipped: Story = {
  args: {
    thread: { ...thread, unread: false, state: 'done' },
    report: threadReport({ ui_blocks: [questionRow({ answered_at: '2026-12-26T09:06:00Z' })] }),
  },
};

/** The main chat shows the start of a long message; the thread has the rest. */
export const Long: Story = { args: { report: threadReport({ content: 'I compared six tariffs. '.repeat(40), is_cut: true }) } };

/** Janus closed the thread, and the task it was for, by itself. */
export const DoneByJanus: Story = {
  args: {
    thread: { ...thread, state: 'done', done_at: '2026-12-26T09:10:00Z', done_by_janus: true, todo: { id: 1, title: 'Pay the bill', done: true } },
    report: threadReport({ content: 'The bill is paid.' }),
  },
};
