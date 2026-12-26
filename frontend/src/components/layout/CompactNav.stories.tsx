import type { Meta, StoryObj } from '@storybook/react';
import { Book, Brain, CalendarDays, LayoutDashboard, ListChecks, Mail, MessageSquare, Settings } from 'lucide-react';
import { MemoryRouter } from 'react-router-dom';

import { CompactNav } from './CompactNav';
import type { NavItem } from './useNavItems';

const items: NavItem[] = [
  { name: 'Dashboard', shortName: 'Home', path: '/', icon: LayoutDashboard },
  { name: 'Chat', shortName: 'Chat', path: '/chat', icon: MessageSquare },
  { name: 'Memory & Knowledge', shortName: 'Memory', path: '/memory', icon: Brain },
  { name: 'Agent Tasks', shortName: 'Tasks', path: '/tasks', icon: ListChecks },
  { name: 'Planner', shortName: 'Planner', path: '/planner', icon: CalendarDays },
  { name: 'Email Preview', shortName: 'Email', path: '/emails', icon: Mail },
  { name: 'Settings', shortName: 'Settings', path: '/settings', icon: Settings },
  { name: 'Documentation', shortName: 'Docs', path: '/docs', icon: Book },
];

const meta = {
  title: 'Layout/CompactNav',
  component: CompactNav,
  args: { items, pathname: '/chat' },
  // The row only exists below `lg`, so the stories show it at phone width.
  parameters: { layout: 'fullscreen', viewport: { defaultViewport: 'mobile1' } },
  decorators: [
    (Story) => (
      <MemoryRouter>
        <div style={{ maxWidth: 390, background: 'rgb(4, 12, 40)' }}>
          <Story />
        </div>
      </MemoryRouter>
    ),
  ],
} satisfies Meta<typeof CompactNav>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const WithBadges: Story = {
  args: {
    items: items.map((item) => {
      if (item.path === '/chat') return { ...item, badge: 1, badgeLabel: '1 new conversation from Janus' };
      if (item.path === '/settings') return { ...item, badge: 120, badgeLabel: '120 suggested automations awaiting review' };
      return item;
    }),
  },
};
