import type { Meta, StoryObj } from '@storybook/react';
import { JanusMark } from './JanusMark';

const meta = {
  title: 'UI/JanusMark',
  component: JanusMark,
  args: { size: 64 },
} satisfies Meta<typeof JanusMark>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Decorative next to the "Janus" word mark: hidden from assistive technology. */
export const Decorative: Story = {};

/** Standing alone, the mark carries its own accessible name. */
export const Labelled: Story = {
  args: { label: 'Janus' },
};

/** One owl per shell: Classic, Terminal, Rusty Console and Owl. */
export const Shells: Story = {
  render: (args) => (
    <div className="flex items-end gap-4">
      <JanusMark {...args} version="v1" />
      <JanusMark {...args} version="v2" />
      <JanusMark {...args} version="v3" />
      <JanusMark {...args} version="v4" />
    </div>
  ),
};

/** Favicon and header sizes, where the split face has to survive. */
export const SmallSizes: Story = {
  render: () => (
    <div className="flex items-end gap-4">
      {[16, 24, 32, 80].map((size) => (
        <JanusMark key={size} size={size} />
      ))}
    </div>
  ),
};
