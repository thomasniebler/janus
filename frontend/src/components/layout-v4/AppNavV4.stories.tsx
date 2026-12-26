import type { Meta, StoryObj } from '@storybook/react';
import { BookOpen, Brain, CalendarDays, LayoutDashboard, ListChecks, Mail, MessageSquare, Settings } from 'lucide-react';
import { MemoryRouter } from 'react-router-dom';

import { withOwlShell } from '../../test/storybookOwlShell';
import { AppNavV4 } from './AppNavV4';

const meta = {
  title: 'LayoutV4/AppNavV4',
  component: AppNavV4,
  args: {
    items: [
      { name: 'Dashboard', path: '/', icon: LayoutDashboard },
      { name: 'Chat', path: '/chat', icon: MessageSquare, badge: 1, badgeLabel: '1 new conversation from Janus' },
      { name: 'Memory & Knowledge', path: '/memory', icon: Brain },
      { name: 'Agent Tasks', path: '/tasks', icon: ListChecks },
      { name: 'Planner', path: '/planner', icon: CalendarDays },
      { name: 'Email Preview', path: '/emails', icon: Mail },
      { name: 'Settings', path: '/settings', icon: Settings, badge: 2, badgeLabel: '2 suggested automations awaiting review' },
      { name: 'Documentation', path: '/docs', icon: BookOpen },
    ],
    pathname: '/planner',
    currentUser: { id: 1, username: 'janus-admin', is_admin: true, google_linked: false, ui_version: 'v4' },
    isWide: true,
    onLogout: () => undefined,
  },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>, withOwlShell()],
} satisfies Meta<typeof AppNavV4>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Wide: Story = {};
/** Narrow screens fold the last entries, and their badges, into "More". */
export const Narrow: Story = {
  args: { isWide: false },
  decorators: [(Story) => <div className="w-[366px] pt-72"><Story /></div>],
};
export const NarrowInsideMore: Story = { ...Narrow, args: { isWide: false, pathname: '/settings' } };
