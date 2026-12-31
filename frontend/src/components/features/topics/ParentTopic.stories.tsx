import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { ParentTopic } from './ParentTopic';

const meta = {
  title: 'Features/Topics/ParentTopic',
  component: ParentTopic,
  args: { topic: { id: 5, title: 'AI' } },
  decorators: [(Story) => <MemoryRouter>{Story()}</MemoryRouter>],
} satisfies Meta<typeof ParentTopic>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
