import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { ListRow, MoreRows } from './listRows';

const meta = {
  title: 'Features/Topics/ListRow',
  component: ListRow,
  args: { title: 'Kitchen renovation', detail: 'Dec 30', isOpen: false, onOpen: fn() },
} satisfies Meta<typeof ListRow>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Plain: Story = {};
export const Open: Story = { args: { isOpen: true } };
export const WithNotes: Story = { args: { alert: 'new version to check', note: 'no text yet' } };
export const More: Story = { render: () => <MoreRows hidden={16} what="topics" onMore={fn()} /> };
