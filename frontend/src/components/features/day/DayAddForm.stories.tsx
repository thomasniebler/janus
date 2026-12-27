import type { Meta, StoryObj } from '@storybook/react';
import { fireEvent, within } from 'storybook/test';

import { withQueryData } from '../../../test/storybookQueryClient';
import { DayAddForm } from './DayAddForm';

const meta = {
  title: 'Features/Day/DayAddForm',
  component: DayAddForm,
  decorators: [withQueryData()],
} satisfies Meta<typeof DayAddForm>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Empty: Story = {};

export const WithTitleAndTime: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await fireEvent.change(canvas.getByLabelText('Title'), { target: { value: 'Change the tyres' } });
    await fireEvent.change(canvas.getByLabelText('When'), { target: { value: '2027-01-02T10:00' } });
  },
};
