import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { REMINDERS_KEY } from '../../../lib/taskBackendsApi';
import { withQueryData } from '../../../test/storybookQueryClient';
import { ReminderList } from './ReminderList';
import { reminder } from './taskBackendFixtures';

const meta = {
  title: 'Features/Planner/ReminderList',
  component: ReminderList,
  args: { frame: (list) => <section aria-label="Reminders" className="max-w-sm">{list}</section> },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
} satisfies Meta<typeof ReminderList>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Open: Story = {
  decorators: [
    withQueryData((client) =>
      client.setQueryData(REMINDERS_KEY, [
        reminder({ due_at: '2026-12-01T12:00:00' }),
        reminder({ id: 2, title: 'Bring the passport', due_at: '2099-01-15T12:00:00', notes: null, source_subject: 'Your trip' }),
      ])
    ),
  ],
};
