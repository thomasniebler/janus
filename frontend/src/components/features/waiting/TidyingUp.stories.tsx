import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { TidyingUp } from './TidyingUp';

const meta = {
  title: 'Features/Waiting/TidyingUp',
  component: TidyingUp,
  args: { counts: [{ kind: 'knowledge', count: 4 }, { kind: 'wiki', count: 1 }, { kind: 'skills', count: 2 }, { kind: 'character', count: 1 }] },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
} satisfies Meta<typeof TidyingUp>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Folded: Story = {};
/** Nothing to tidy: the line is gone. */
export const Empty: Story = { args: { counts: [] } };
