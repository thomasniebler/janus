import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withQueryData } from '../../test/storybookQueryClient';
import { questionItem, waitingList } from '../features/waiting/waitingFixtures';
import { OwlBand, OwlInHeader } from './OwlBand';

const meta = {
  title: 'Layout/OwlBand',
  component: OwlBand,
  args: { shell: 'v1' },
  decorators: [
    (Story) => <MemoryRouter><Story /></MemoryRouter>,
    withQueryData((queryClient) => {
      queryClient.setQueryData(['waiting'], waitingList([questionItem]));
    }),
  ],
  parameters: { layout: 'fullscreen', backgrounds: { default: 'dark' } },
} satisfies Meta<typeof OwlBand>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Classic: Story = {};
export const Terminal: Story = { args: { shell: 'v2' } };
export const RustyConsole: Story = { args: { shell: 'v3' } };

/** What a phone shows instead: the owl inside the header row. Needs a viewport below 768 px. */
export const InAPhoneHeader: Story = {
  parameters: { viewport: { defaultViewport: 'mobile1' } },
  render: ({ shell }) => (
    <div className="flex h-12 w-[390px] items-center px-4">
      <OwlInHeader shell={shell} />
    </div>
  ),
};
