import type { Meta, StoryObj } from '@storybook/react';

import { ApprovalContent } from './ApprovalContent';
import { approvalItem } from './waitingFixtures';

const approval = approvalItem.approval!;

const meta = {
  title: 'Features/Waiting/ApprovalContent',
  component: ApprovalContent,
  args: { approval },
} satisfies Meta<typeof ApprovalContent>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Mail: Story = {};
/** Nothing is cut: a long text scrolls. */
export const LongText: Story = { args: { approval: { ...approval, args: { to: 'a@example.com', body: 'One more line.\n'.repeat(60) } } } };
export const WithoutArguments: Story = { args: { approval: { ...approval, args: {} } } };
