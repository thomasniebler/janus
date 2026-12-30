import type { Meta, StoryObj } from '@storybook/react';
import { fireEvent, within } from 'storybook/test';

import { EVENT_CALENDARS_KEY } from '../../../lib/eventCalendars';
import { withQueryData } from '../../../test/storybookQueryClient';
import { eventCalendars } from '../planner/eventCalendarFixtures';
import { DayAddForm } from './DayAddForm';

const meta = {
  title: 'Features/Day/DayAddForm',
  component: DayAddForm,
} satisfies Meta<typeof DayAddForm>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Empty: Story = { decorators: [withQueryData()] };

/** With calendars Janus may write to, the event names the one it goes into. */
export const WithTitleAndTime: Story = {
  decorators: [withQueryData((client) => client.setQueryData(EVENT_CALENDARS_KEY, eventCalendars('family')))],
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await fireEvent.change(canvas.getByLabelText('Title'), { target: { value: 'Change the tyres' } });
    await fireEvent.change(canvas.getByLabelText('When'), { target: { value: '2027-01-02T10:00' } });
  },
};
