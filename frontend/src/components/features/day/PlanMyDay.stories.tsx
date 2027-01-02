import type { Meta, StoryObj } from '@storybook/react';

import { withQueryData } from '../../../test/storybookQueryClient';
import { PlanMyDay } from './PlanMyDay';

const meta = {
  title: 'Features/Day/PlanMyDay',
  component: PlanMyDay,
  decorators: [withQueryData()],
} satisfies Meta<typeof PlanMyDay>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Before the user asks. What the plan came to is said beside the button (see the component test for each line). */
export const Idle: Story = {};
