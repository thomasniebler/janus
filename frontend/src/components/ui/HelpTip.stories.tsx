import type { Meta, StoryObj } from '@storybook/react';
import { userEvent, within } from 'storybook/test';
import { HelpTip } from './HelpTip';

const meta = {
  title: 'UI/HelpTip',
  component: HelpTip,
  args: { label: 'Webhooks', children: 'A URL that outside services can send signed JSON to.' },
  render: (args) => (
    <div className="flex items-center gap-1 p-6">
      <h2 className="text-lg font-bold">Webhooks</h2>
      <HelpTip {...args} />
    </div>
  ),
} satisfies Meta<typeof HelpTip>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Closed: Story = {};

export const Open: Story = {
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Help: Webhooks' }));
  },
};

export const OpenWithSteps: Story = {
  ...Open,
  args: {
    children: (
      <>
        <p>To create a webhook:</p>
        <ol>
          <li>Give it a name.</li>
          <li>Copy the URL and the secret.</li>
        </ol>
      </>
    ),
  },
};
