import type { Meta, StoryObj } from '@storybook/react';
import { measuredSleep } from '../../../test/coachFixtures';
import { WeekQuestions } from './WeekQuestions';

const meta = {
  title: 'Features/Coaches/WeekQuestions',
  component: WeekQuestions,
  args: { asks: { asks_sleep: true, asks_stress: true }, measured: null, value: { sleep: null, stress: null }, onChange: () => {} },
} satisfies Meta<typeof WeekQuestions>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Asked: Story = {};

export const Measured: Story = { args: { measured: measuredSleep } };

/** A kind of coach that only asks about stress. */
export const OnlyStress: Story = { args: { asks: { asks_sleep: false, asks_stress: true } } };
