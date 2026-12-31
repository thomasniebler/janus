import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { OwlLine } from './OwlLine';

const meta = {
  title: 'Features/Waiting/OwlLine',
  component: OwlLine,
  args: { owl: { line: '3 things need you', count: 3 }, className: 'text-lg font-semibold' },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
} satisfies Meta<typeof OwlLine>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Leads to the list. */
export const SomethingWaits: Story = {};
export const NothingWaits: Story = { args: { owl: { line: 'All quiet', count: 0 } } };
