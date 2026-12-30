import type { Meta, StoryObj } from '@storybook/react';

import { EVENT_CALENDARS_KEY } from '../../../lib/eventCalendars';
import { withQueryData } from '../../../test/storybookQueryClient';
import { eventCalendars } from './eventCalendarFixtures';
import { NewEventsCard } from './NewEventsCard';

const chosen = (id: string | null) => ({ decorators: [withQueryData((client) => client.setQueryData(EVENT_CALENDARS_KEY, eventCalendars(id)))] });

const meta = { title: 'Features/Planner/NewEventsCard', component: NewEventsCard } satisfies Meta<typeof NewEventsCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const OnlyInJanus: Story = chosen(null);
export const IntoACalendar: Story = chosen('family');
