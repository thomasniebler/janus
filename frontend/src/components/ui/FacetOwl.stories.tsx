import type { Meta, StoryObj } from '@storybook/react';

import { FacetOwl } from './FacetOwl';
import type { OwlMood } from './Owl';

const MOODS: OwlMood[] = ['awake', 'alert', 'thinking', 'ruffled', 'happy', 'asleep', 'sick', 'wild'];

const meta = {
  title: 'UI/FacetOwl',
  component: FacetOwl,
  args: { shell: 'v1', mood: 'awake', time: new Date(2026, 11, 28, 8, 5), count: 2, label: 'Janus the owl', className: 'w-64' },
  parameters: { backgrounds: { default: 'dark' } },
} satisfies Meta<typeof FacetOwl>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Classic: Story = {};
export const Terminal: Story = { args: { shell: 'v2' } };
export const RustyConsole: Story = { args: { shell: 'v3' } };
export const ManyQuestions: Story = { args: { count: 12 } };
/** Every mood in every shell. */
export const Moods: Story = {
  render: (args) => (
    <div className="grid grid-cols-8 gap-4 bg-[#0a0f14] p-4">
      {(['v1', 'v2', 'v3'] as const).flatMap((shell) => MOODS.map((mood) => <FacetOwl key={shell + mood} {...args} shell={shell} mood={mood} className="w-32" />))}
    </div>
  ),
};
