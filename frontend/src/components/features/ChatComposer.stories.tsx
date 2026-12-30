import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { MAX_QUEUED_MESSAGES, type QueuedMessage } from '../../contexts/chatSession';
import { ChatComposerView } from './ChatComposer';

const idleDictation = { supported: true, listening: false, interim: '', error: null, toggle: fn() };

const queued: QueuedMessage[] = [
  { id: 'q-1', text: 'Also check whether Friday is free', status: 'queued' },
  { id: 'q-2', text: 'And skip the gym this week', status: 'steering' },
  { id: 'q-3', text: 'Send me the summary when you are done', status: 'sent' },
];

const meta: Meta<typeof ChatComposerView> = {
  title: 'Features/ChatComposer',
  component: ChatComposerView,
  args: {
    draft: '',
    onDraftChange: fn(),
    files: [],
    onAddFiles: fn(),
    onRemoveFile: fn(),
    onSend: fn(),
    isBusy: false,
    isStopping: false,
    onStop: fn(),
    activity: null,
    queued: [],
    onRemoveQueued: fn(),
    onEditQueued: fn(),
    onSendQueuedNow: fn(),
    dictation: idleDictation,
    onStartTalk: fn(),
  },
  decorators: [
    (Story) => (
      <div className="max-w-md">
        <Story />
      </div>
    ),
  ],
};

export default meta;
type Story = StoryObj<typeof ChatComposerView>;

export const Idle: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('button', { name: 'Send message' })).toBeDisabled();
    await expect(canvas.queryByRole('button', { name: 'Stop reply' })).not.toBeInTheDocument();
  },
};

export const WithDraft: Story = {
  args: { draft: 'Summarise my inbox' },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Send message' }));
    await expect(args.onSend).toHaveBeenCalled();
  },
};

/** Files go with the message, also without any text. */
export const WithFiles: Story = {
  args: {
    files: [
      {
        key: 'a',
        name: 'contract.pdf',
        status: 'ready',
        file: { id: 'a', kind: 'document', name: 'contract.pdf', mime_type: 'application/pdf', size_bytes: 82000 },
      },
    ],
    queued: [{ id: 'q-1', text: '', status: 'sent', fileCount: 2 }],
  },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText('2 files')).toBeInTheDocument();
    await userEvent.click(canvas.getByRole('button', { name: 'Send message' }));
    await expect(args.onSend).toHaveBeenCalled();
  },
};

/** Janus is working: the input stays usable, Send queues, and Stop ends the reply. */
export const WhileJanusWorks: Story = {
  args: { isBusy: true, activity: 'Janus is using search emails…', draft: 'One more thing' },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('textbox', { name: 'Message' })).toBeEnabled();
    await expect(canvas.getByRole('status')).toHaveTextContent('Janus is using search emails…');
    await expect(canvas.getByRole('button', { name: 'Queue message' })).toBeEnabled();
    await userEvent.click(canvas.getByRole('button', { name: 'Stop reply' }));
    await expect(args.onStop).toHaveBeenCalled();
  },
};

export const Stopping: Story = {
  args: { isBusy: true, isStopping: true, activity: 'Stopping after send mail finishes…' },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('button', { name: 'Stop reply' })).toBeDisabled();
  },
};

/** One message waits; one was sent into the running reply. */
export const WithQueue: Story = {
  args: { isBusy: true, activity: 'Janus is replying…', queued },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText('Adding to the current reply…')).toBeInTheDocument();
    await userEvent.click(canvas.getByRole('button', { name: /Send now/ }));
    await expect(args.onSendQueuedNow).toHaveBeenCalledWith('q-1');
    await userEvent.click(canvas.getByRole('button', { name: `Edit queued message: ${queued[0].text}` }));
    await expect(args.onEditQueued).toHaveBeenCalledWith('q-1');
    // A message already sent into the reply can no longer be changed.
    await expect(canvas.queryByRole('button', { name: `Remove queued message: ${queued[1].text}` })).not.toBeInTheDocument();
  },
};

export const QueueFull: Story = {
  args: {
    isBusy: true,
    draft: 'Too many',
    queued: Array.from({ length: MAX_QUEUED_MESSAGES }, (_, index) => ({
      id: `q-${index}`,
      text: `Waiting message ${index + 1}`,
      status: 'queued' as const,
    })),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('button', { name: 'Queue message' })).toBeDisabled();
    await expect(canvas.getByRole('status')).toHaveTextContent('messages are waiting');
  },
};

export const Dictating: Story = {
  args: { draft: 'Remind me to', dictation: { ...idleDictation, listening: true, interim: 'call Ana' } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('textbox', { name: 'Message' })).toHaveValue('Remind me to call Ana');
    await expect(canvas.getByRole('button', { name: 'Stop dictation' })).toHaveAttribute('aria-pressed', 'true');
  },
};

/** A browser without speech recognition: no microphone or talk buttons. */
export const WithoutSpeech: Story = {
  args: { dictation: { ...idleDictation, supported: false }, onStartTalk: undefined },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.queryByRole('button', { name: 'Dictate' })).not.toBeInTheDocument();
    await expect(canvas.queryByRole('button', { name: 'Talk to Janus' })).not.toBeInTheDocument();
  },
};
