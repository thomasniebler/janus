import type { Meta, StoryObj } from '@storybook/react';
import { Input } from '../../ui/Input';
import { FoldedFields } from './FoldedFields';

const meta = {
  title: 'Features/Coaches/FoldedFields',
  component: FoldedFields,
  args: { label: 'More settings: asks at 19:30', children: <Input label="Evening question at" type="time" defaultValue="19:30" /> },
} satisfies Meta<typeof FoldedFields>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {};
