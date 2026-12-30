import type { Meta, StoryObj } from '@storybook/react';

import { withOwlShell } from '../../../test/storybookOwlShell';
import { dayAhead } from './dayAhead';
import { DayBranch } from './DayBranch';
import { event, NOW, task } from './nowFixtures';

const items = dayAhead(
  [event(1, 'Team meeting', '2026-12-28T09:00:00Z', '2026-12-28T10:00:00Z'), event(2, 'Dentist', '2026-12-28T14:30:00Z', '2026-12-28T15:00:00Z', { read_only: true, calendar_name: 'Family', calendar_color: '#ef6c00' })],
  [task(3, 'Start the tax return', '2026-12-27T10:00:00Z'), task(4, 'Send the signed contract and the annex to Anna', '2026-12-30T10:00:00Z')],
  NOW
);

const meta = {
  title: 'Features/Now/DayBranch',
  component: DayBranch,
  args: { items, variant: 'upright' },
} satisfies Meta<typeof DayBranch>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Upright: Story = { decorators: [withOwlShell()] };
export const Hanging: Story = { args: { variant: 'hanging' }, decorators: [withOwlShell('bg-v4-bg')] };
