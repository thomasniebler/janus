import type { Meta, StoryObj } from '@storybook/react';

import { event, task } from '../now/nowFixtures';
import { DayGroupCard } from './DayGroupCard';
import { suggestion } from './dayFixtures';

const meta = {
  title: 'Features/Day/DayGroupCard',
  component: DayGroupCard,
  args: {
    group: {
      key: 'day-1',
      label: 'Tomorrow, Mon, Dec 28',
      events: [
        event(1, 'Dentist', '2026-12-28T09:00:00', '2026-12-28T10:00:00', { location: 'Dr. White' }),
        event(2, 'Team meeting', '2026-12-28T14:00:00', '2026-12-28T15:00:00', { read_only: true, source: 'imported', source_label: 'Google Calendar', calendar_name: 'Work', calendar_color: '#4285f4' }),
      ],
      tasks: [
        task(3, 'Slides for the meeting', '2026-12-28T13:00:00'),
        task(4, 'Review the release', '2026-12-28T15:00:00', { read_only: true, source: 'imported', source_label: 'Jira' }),
      ],
    },
    onDone: () => undefined,
    onDelete: () => undefined,
  },
} satisfies Meta<typeof DayGroupCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const EventsAndTasks: Story = {};

export const EventWithSuggestedChange: Story = {
  args: {
    suggestions: [
      suggestion(9, 'Dentist', { suggestion_type: 'event_update', target_event_id: 1, start_time: '2026-12-28T10:30:00', reason: 'The practice offers 11:30' }),
    ],
    onAnswer: () => undefined,
  },
};

export const Overdue: Story = {
  args: { group: { key: 'overdue', label: 'Overdue', events: [], tasks: [task(5, 'Pay the electricity bill', '2026-12-20T10:00:00')] } },
};

export const NothingPlanned: Story = {
  args: { group: { key: 'day-0', label: 'Today, Sun, Dec 27', events: [], tasks: [] }, emptyText: 'Nothing planned.' },
};
