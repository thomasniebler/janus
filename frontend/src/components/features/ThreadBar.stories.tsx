import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { MemoryRouter } from 'react-router-dom';

import { withQueryData } from '../../test/storybookQueryClient';
import { chatThread, mainChat, workSteps } from '../../test/chatFixtures';
import { InterruptedNotice, ThreadBar } from './ThreadBar';

const meta: Meta<typeof ThreadBar> = {
  title: 'Features/ThreadBar',
  component: ThreadBar,
  args: { thread: chatThread(), title: 'Train to Hamburg', onLeave: fn(), onSetDone: fn() },
  decorators: [(Story) => <MemoryRouter>{Story()}</MemoryRouter>, withQueryData()],
};

export default meta;
type Story = StoryObj<typeof ThreadBar>;

/** The thread fills the chat; the arrow leads back to the main chat. */
export const FillsTheChat: Story = {
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Back to the main chat' }));
    await expect(args.onLeave).toHaveBeenCalled();
    await userEvent.click(canvas.getByRole('button', { name: 'Done' }));
    await expect(args.onSetDone).toHaveBeenCalledWith(true);
  },
};

export const AboutATopic: Story = { args: { thread: chatThread({ topic: { id: 1, title: 'Trip to Hamburg' } }) } };

export const BesideTheMainChat: Story = { args: { isPane: true } };

/** Janus started it: the task it was given can be unfolded. */
export const WithTask: Story = {
  args: { isPane: true, thread: chatThread({ brief: 'Find trains to Hamburg on January 9, arriving before noon.' }) },
};

/** One line with the current step; it unfolds to the approach and all steps. */
export const WithSteps: Story = {
  args: { isPane: true, thread: chatThread({ state: 'running', work_steps: workSteps }) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByText('Step 3 of 4: Compare prices'));
    await expect(canvas.getByText('Suggest one')).toBeVisible();
  },
};

export const Done: Story = { args: { thread: chatThread({ state: 'done', done_at: '2026-12-26T10:00:00Z' }) } };

export const InterruptedThread: Story = {
  render: () => <InterruptedNotice conversation={chatThread({ state: 'interrupted' })} onContinue={fn()} />,
};

export const InterruptedMainChat: Story = {
  render: () => <InterruptedNotice conversation={{ ...mainChat, state: 'interrupted' }} onContinue={fn()} />,
};
