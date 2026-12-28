import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import type { AnswerTier } from '../../types';
import { TierSelect, ToolPicker } from './A2ASharing';

const TOOLS = [{ id: 'mail', name: 'Mail', available: true }, { id: 'calendar', name: 'Calendar', available: true }, { id: 'wiki', name: 'Wiki', available: true }];

const Sharing = ({ tools, tier }: { tools: string[]; tier: AnswerTier }) => {
  const [selected, setSelected] = useState(tools);
  const [value, setValue] = useState(tier);
  return (
    <div className="space-y-4">
      <ToolPicker tools={TOOLS} selected={selected} onChange={setSelected} legend="What it may read" />
      <TierSelect id="tier" value={value} onChange={setValue} />
    </div>
  );
};

const meta = { title: 'Features/A2ASharing', component: Sharing } satisfies Meta<typeof Sharing>;

export default meta;

type Story = StoryObj<typeof meta>;

export const SomeTools: Story = { args: { tools: ['mail'], tier: 'pointer' } };

/** Nothing ticked: a warning says that every question is refused. */
export const NothingShared: Story = { args: { tools: [], tier: 'none' } };

export const FullAnswers: Story = { args: { tools: ['mail', 'calendar'], tier: 'full' } };
