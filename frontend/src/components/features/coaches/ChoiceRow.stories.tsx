import type { Meta, StoryObj } from '@storybook/react';
import { ChoiceRow } from './ChoiceRow';

const meta = {
  title: 'Features/Coaches/ChoiceRow',
  component: ChoiceRow,
  args: { label: 'How did it feel?', options: [['easy', 'Easy'], ['medium', 'Medium'], ['hard', 'Hard']], value: null, onChange: () => {} },
} satisfies Meta<typeof ChoiceRow>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Unanswered: Story = {};

export const Answered: Story = { args: { value: 'medium' } };
