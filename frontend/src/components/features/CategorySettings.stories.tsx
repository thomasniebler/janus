import type { Meta, StoryObj } from '@storybook/react';
import { withQueryData } from '../../test/storybookQueryClient';
import { CategorySettings } from './CategorySettings';
import { toolRegistrySample } from './triggers/triggerFixtures';

const messaging = toolRegistrySample.categories[0];
const messagingTools = toolRegistrySample.builtins.filter((tool) => tool.category === 'messaging');

const meta = {
  title: 'Features/CategorySettings',
  component: CategorySettings,
  decorators: [withQueryData(() => {})],
  args: { category: messaging, tools: messagingTools },
} satisfies Meta<typeof CategorySettings>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Nothing set: every switch says Inherit, so the mode and each tool's default apply. */
export const Inherit: Story = {};

/** "No sending unattended by default": Messaging's writing tools are Off unattended and always ask in chat. */
export const WritingOff: Story = {
  args: { category: { ...messaging, write: { unattended_allowed: false, chat_mode: 'ask' } } },
};

/** Reading is allowed unattended and the writing tools are withheld from chat. */
export const BothSet: Story = {
  args: {
    category: { ...messaging, read: { unattended_allowed: true, chat_mode: null }, write: { unattended_allowed: null, chat_mode: 'off' } },
  },
};

/** A category with only reading tools has no writing row. */
export const ReadingOnly: Story = {
  args: { tools: messagingTools.filter((tool) => tool.operation === 'read') },
};
