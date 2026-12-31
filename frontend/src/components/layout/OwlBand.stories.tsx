import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withQueryData } from '../../test/storybookQueryClient';
import { questionItem, waitingList } from '../features/waiting/waitingFixtures';
import { OwlBand } from './OwlBand';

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
