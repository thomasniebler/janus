import type { Meta, StoryObj } from '@storybook/react';
import { ToolLegend, ToolLine } from './ToolLine';
import { toolRegistrySample } from './triggers/triggerFixtures';

const byId = (id: string) => toolRegistrySample.builtins.find((tool) => tool.id === id)!;

const meta = {
  title: 'Features/ToolLine',
  component: ToolLine,
  decorators: [
    (Story) => (
      <ul className="max-w-3xl divide-y divide-white/10 rounded-xl border border-white/10">
        <Story />
      </ul>
    ),
  ],
  args: { tool: byId('mail'), busy: false, cardSaysNotConnected: false, onChat: () => {}, onUnattended: () => {}, onReset: () => {} },
} satisfies Meta<typeof ToolLine>;

export default meta;

type Story = StoryObj<typeof meta>;

/** A read line: eye icon, low or medium risk pill, an Unattended switch and "In chat: Allowed". */
export const Read: Story = {};

/** A write line that asks in chat and is Off unattended by default. */
export const WriteAsksInChat: Story = { args: { tool: byId('mail.send') } };

/** Read and write in one toolbox: both icons. */
export const ReadWrite: Story = { args: { tool: byId('memory') } };

/** The core tools are in every run: "Always included" and no switch. */
export const AlwaysIncluded: Story = { args: { tool: byId('core') } };

/** A locked line says why under its description and has no Unattended switch. */
export const Locked: Story = { args: { tool: byId('triggers') } };

/** Not connected: the line says so (unless its card already does). */
export const NotConnected: Story = { args: { tool: byId('calendar') } };

/** The value comes from the category's general settings, and a changed switch can be reset. */
export const SetByCategory: Story = {
  args: { tool: { ...byId('mail.send'), unattended_allowed: true, unattended_source: 'category' as const } },
};

/** What the icons and colours mean. */
export const Legend: Story = {
  render: () => <ToolLegend />,
};
