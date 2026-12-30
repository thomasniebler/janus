import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import type { ChatAttachment } from '../../lib/chatAttachments';
import { DraftAttachmentList, MessageAttachments } from './ChatAttachments';

const contract: ChatAttachment = {
  id: 'contract',
  kind: 'document',
  name: 'service-contract.pdf',
  mime_type: 'application/pdf',
  size_bytes: 82000,
};

const meta: Meta<typeof DraftAttachmentList> = {
  title: 'Features/ChatAttachments',
  component: DraftAttachmentList,
  args: { files: [], onRemove: fn() },
  decorators: [
    (Story) => (
      <div className="max-w-md p-3">
        <Story />
      </div>
    ),
  ],
};

export default meta;
type Story = StoryObj<typeof DraftAttachmentList>;

/** Beside the input: one file on its way, one ready, one the server refused. */
export const Draft: Story = {
  args: {
    files: [
      { key: 'a', name: 'boiler.jpg', status: 'uploading' },
      { key: 'b', name: contract.name, status: 'ready', file: contract },
      { key: 'c', name: 'tool.exe', status: 'error', error: 'Janus cannot read this kind of file.' },
    ],
  },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText('Uploading…')).toBeInTheDocument();
    await expect(canvas.getByRole('alert')).toHaveTextContent('Janus cannot read this kind of file.');
    await userEvent.click(canvas.getByRole('button', { name: 'Remove tool.exe' }));
    await expect(args.onRemove).toHaveBeenCalledWith('c');
  },
};

/** In the transcript: a document to download. */
export const Sent: Story = {
  render: () => <MessageAttachments attachments={[contract]} />,
  play: async ({ canvasElement }) => {
    const link = within(canvasElement).getByRole('link', { name: contract.name });
    await expect(link).toHaveAttribute('download', contract.name);
  },
};

/** An image that no longer loads is named instead. */
export const MissingImage: Story = {
  render: () => <MessageAttachments attachments={[{ ...contract, id: 'gone', kind: 'image', name: 'boiler.jpg' }]} />,
};
