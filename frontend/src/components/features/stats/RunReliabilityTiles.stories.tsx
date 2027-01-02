import type { Meta, StoryObj } from '@storybook/react';
import { RunReliabilityTiles } from './RunReliabilityTiles';
import { makeStatsSample } from './statsFixtures';

const triggers = makeStatsSample(14).triggers;

const meta = { title: 'Features/Stats/RunReliabilityTiles', component: RunReliabilityTiles } satisfies Meta<typeof RunReliabilityTiles>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Some follow-ups and some interrupted runs in the range. */
export const Populated: Story = { args: { triggers } };

/** Nothing was scheduled as a follow-up and no run needed a second attempt. */
export const Quiet: Story = {
  args: {
    triggers: {
      ...triggers,
      follow_ups: { scheduled: 0, completed: 0, given_up: 0, cancelled: 0, pending: 0, completion_rate: null },
      interrupted: { runs: 0, recovered: 0, given_up: 0, cancelled: 0, pending: 0, retried_by_hand: 0, recovery_rate: null },
    },
  },
};

/** Runs were interrupted but none has ended yet, so there is no rate. */
export const StillTrying: Story = {
  args: {
    triggers: {
      ...triggers,
      interrupted: { runs: 2, recovered: 0, given_up: 0, cancelled: 0, pending: 2, retried_by_hand: 0, recovery_rate: null },
    },
  },
};
