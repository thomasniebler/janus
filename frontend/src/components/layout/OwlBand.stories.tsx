import type { Meta, StoryObj } from '@storybook/react';

import { withQueryData } from '../../test/storybookQueryClient';
import { suggestion } from '../features/day/dayFixtures';
import { OwlBand } from './OwlBand';

const meta = {
  title: 'Layout/OwlBand',
  component: OwlBand,
  args: { shell: 'v1' },
  decorators: [
    withQueryData((queryClient) => {
      queryClient.setQueryData(['planner', 'suggestions'], [suggestion(1, 'Pay the electricity bill')]);
      queryClient.setQueryData(['conversations'], []);
    }),
  ],
  parameters: { layout: 'fullscreen', backgrounds: { default: 'dark' } },
} satisfies Meta<typeof OwlBand>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Classic: Story = {};
export const Terminal: Story = { args: { shell: 'v2' } };
export const RustyConsole: Story = { args: { shell: 'v3' } };
