import type { Meta, StoryObj } from '@storybook/react';

import { JanusBubble } from './JanusBubble';

const meta: Meta<typeof JanusBubble> = {
  title: 'Features/JanusBubble',
  component: JanusBubble,
  args: { children: 'The 9:06 is direct and takes 2:15 h.' },
};

export default meta;
type Story = StoryObj<typeof JanusBubble>;

export const Said: Story = {};

export const Writing: Story = { args: { isActive: true } };
