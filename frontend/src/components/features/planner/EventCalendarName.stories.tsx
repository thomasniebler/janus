import type { Meta, StoryObj } from '@storybook/react';

import { EventCalendarName } from './EventCalendarName';

const meta = {
  title: 'Features/Planner/EventCalendarName',
  component: EventCalendarName,
  args: { event: { source_label: 'Google Calendar', calendar_name: 'Family', calendar_color: '#ef6c00' } },
} satisfies Meta<typeof EventCalendarName>;

export default meta;
type Story = StoryObj<typeof meta>;

export const WithItsColour: Story = {};
export const OnlyInJanus: Story = { args: { event: { source_label: 'Manual', calendar_name: 'Janus' } } };
/** Until the next sync has read the names, only the source is known. */
export const NameNotReadYet: Story = { args: { event: { source_label: 'Google Calendar', calendar_name: null } } };
