import type { Meta, StoryObj } from '@storybook/react';

import { withQueryData } from '../../../test/storybookQueryClient';
import { MemoryFactEditor } from './MemoryFactEditor';
import { fact } from './factFixtures';

const meta = {
  title: 'Features/Memory/MemoryFactEditor',
  component: MemoryFactEditor,
  decorators: [withQueryData()],
  args: { fact: fact(1, 'Lena is vegetarian', { detail: 'Since 2019', category: 'people' }), onDone: () => undefined },
} satisfies Meta<typeof MemoryFactEditor>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Sorted: Story = {};
export const NotSortedYet: Story = { args: { fact: fact(2, 'Runs on Tuesdays') } };
