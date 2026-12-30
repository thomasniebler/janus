import type { Meta, StoryObj } from '@storybook/react';

import { EVENT_CALENDARS_KEY } from '../../lib/eventCalendars';
import { withQueryData } from '../../test/storybookQueryClient';
import { eventCalendars } from './planner/eventCalendarFixtures';
import { DashboardEventForm } from './DashboardEventForm';

const meta = { title: 'Features/DashboardEventForm', component: DashboardEventForm } satisfies Meta<typeof DashboardEventForm>;

export default meta;
type Story = StoryObj<typeof meta>;

export const OnlyJanus: Story = { decorators: [withQueryData()] };
export const WithCalendars: Story = {
  decorators: [withQueryData((client) => client.setQueryData(EVENT_CALENDARS_KEY, eventCalendars('family')))],
};
