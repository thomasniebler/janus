import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { TalkModePanel } from './TalkModePanel';

const talk = {
  state: 'listening' as const,
  interim: 'what is on my',
  error: null,
  privacyNote: 'Speech is recognised by your browser. Janus only receives the text.',
  start: fn(),
  interrupt: fn(),
  pause: fn(),
  end: fn(),
};

const meta: Meta<typeof TalkModePanel> = {
  title: 'Features/TalkModePanel',
  component: TalkModePanel,
  args: { talk, characterName: 'Janus', activity: null },
  decorators: [
    (Story) => (
      <div className="max-w-md">
        <Story />
      </div>
    ),
  ],
};

export default meta;
type Story = StoryObj<typeof TalkModePanel>;

export const Listening: Story = {
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText('Listening…')).toBeInTheDocument();
    await expect(canvas.getByText('what is on my')).toBeInTheDocument();
    await userEvent.click(canvas.getByRole('button', { name: 'Pause' }));
    await expect(args.talk.pause).toHaveBeenCalled();
  },
};

export const Thinking: Story = {
  args: { talk: { ...talk, state: 'thinking', interim: '' }, activity: 'Janus is using search emails…' },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText('Janus is using search emails…')).toBeInTheDocument();
  },
};

export const Speaking: Story = {
  args: { talk: { ...talk, state: 'speaking', interim: '' } },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText('Janus is speaking…')).toBeInTheDocument();
    await userEvent.click(canvas.getByRole('button', { name: 'Interrupt' }));
    await expect(args.talk.interrupt).toHaveBeenCalled();
  },
};

export const Paused: Story = {
  args: { talk: { ...talk, state: 'paused', interim: '' } },
  play: async ({ args, canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Talk' }));
    await expect(args.talk.start).toHaveBeenCalled();
  },
};

export const MicrophoneBlocked: Story = {
  args: {
    talk: {
      ...talk,
      state: 'error',
      interim: '',
      error: 'Janus cannot use the microphone. Allow microphone access for this site and try again.',
    },
  },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText(/Allow microphone access/)).toBeInTheDocument();
    await userEvent.click(canvas.getByRole('button', { name: 'End talk mode' }));
    await expect(args.talk.end).toHaveBeenCalled();
  },
};
