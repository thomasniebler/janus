import type { Meta, StoryObj } from '@storybook/react';

import { PhoneChatFrame } from './PhoneChatFrame';

const meta = {
  title: 'Layout/PhoneChatFrame',
  component: PhoneChatFrame,
  args: { children: <p className="p-4">The chat page fills this frame, in the colours of the active shell.</p> },
  parameters: { layout: 'fullscreen', viewport: { defaultViewport: 'mobile1' } },
} satisfies Meta<typeof PhoneChatFrame>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const Owl: Story = {
  decorators: [
    (Story) => (
      <div className="ui-v4">
        <Story />
      </div>
    ),
  ],
};
