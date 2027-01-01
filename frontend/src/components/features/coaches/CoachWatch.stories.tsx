import type { Meta, StoryObj } from '@storybook/react';
import type { Coach } from '../../../lib/coachesApi';
import { idleActions, offeredCoach, watchCoach } from '../../../test/coachFixtures';
import { withQueryData } from '../../../test/storybookQueryClient';
import { WatchPart } from './CoachWatch';

const meta = {
  title: 'Features/Coaches/CoachWatch',
  component: WatchPart,
  decorators: [withQueryData()],
  args: { coach: watchCoach, state: 'on', actions: idleActions },
} satisfies Meta<typeof WatchPart>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Connected: Story = {};

export const PolarRefuses: Story = {
  args: { coach: { ...watchCoach, watch: { ...watchCoach.watch, sync_error: 'Polar no longer lets Janus in. Connect Polar again.' } } as Coach },
};

/** Asked once, above the plan. */
export const Offer: Story = { args: { coach: offeredCoach, state: 'offer' } };

/** In the settings, after a "No". */
export const Setting: Story = { args: { coach: { ...offeredCoach, watch: { ...offeredCoach.watch, state: 'off' } } as Coach, state: 'off' } };
