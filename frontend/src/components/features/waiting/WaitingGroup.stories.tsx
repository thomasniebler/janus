import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withStillChat } from '../../../test/chatFixtures';
import { runningCoach } from '../../../test/coachFixtures';
import { withOwlShell } from '../../../test/storybookOwlShell';
import { withQueryData } from '../../../test/storybookQueryClient';
import { WaitingGroup } from './WaitingGroup';
import { allItems } from './waitingFixtures';

const meta = {
  title: 'Features/Waiting/WaitingGroup',
  component: WaitingGroup,
  args: {
    title: 'I can’t go on without you',
    hint: 'These threads stand still until you answer.',
    items: allItems.filter((item) => item.is_blocking),
  },
  decorators: [
    (Story) => <MemoryRouter><Story /></MemoryRouter>,
    withStillChat(),
    withQueryData((queryClient) => queryClient.setQueryData(['coaches'], { coaches: [runningCoach], google_connected: false, drive_allowed: false })),
  ],
} satisfies Meta<typeof WaitingGroup>;

export default meta;

type Story = StoryObj<typeof meta>;

const calm = {
  title: 'When you have a moment',
  hint: 'Nothing stands still here.',
  items: allItems.filter((item) => !item.is_blocking),
};

export const Blocking: Story = {};
export const Calm: Story = { args: calm };
export const BlockingOnTheOwl: Story = { decorators: [withOwlShell()] };
export const CalmOnTheOwl: Story = { args: calm, decorators: [withOwlShell()] };
export const Plain: Story = { decorators: [(Story) => <div className="ui-v5 bg-v5-bg p-6 text-v5-text"><Story /></div>] };
