import type { Meta, StoryObj } from '@storybook/react';

import { eventCalendars } from './eventCalendarFixtures';
import { EventTargetSelect } from './EventTargetSelect';

const meta = {
  title: 'Features/Planner/EventTargetSelect',
  component: EventTargetSelect,
  args: { calendars: eventCalendars().calendars, value: 'work', onChange: () => {} },
} satisfies Meta<typeof EventTargetSelect>;

export default meta;
type Story = StoryObj<typeof meta>;

export const InAForm: Story = {};
export const WithLabel: Story = { args: { label: 'New events go into', value: null } };
/** Without a calendar Janus may write to, nothing is shown. */
export const NothingToChoose: Story = { args: { calendars: [] } };
