import type { Meta, StoryObj } from '@storybook/react';
import { measuredSleep } from '../../../test/coachFixtures';
import { WeekQuestions } from './WeekQuestions';

const meta = {
  title: 'Features/Coaches/WeekQuestions',
  component: WeekQuestions,
  args: { measured: null, value: { sleep: null, stress: null }, onChange: () => {} },
} satisfies Meta<typeof WeekQuestions>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Asked: Story = {};

export const Measured: Story = { args: { measured: measuredSleep } };
