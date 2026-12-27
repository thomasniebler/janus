import type { Meta, StoryObj } from '@storybook/react';
import { sheetPreview } from '../../../test/coachFixtures';
import { withQueryData } from '../../../test/storybookQueryClient';
import { SheetPicker } from './SheetPicker';

const meta = {
  title: 'Features/Coaches/SheetPicker',
  component: SheetPicker,
  decorators: [withQueryData()],
  args: { preview: null, onChange: () => {} },
} satisfies Meta<typeof SheetPicker>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Search: Story = {};

export const PlanFound: Story = { args: { preview: sheetPreview } };

export const NoPlanInThisTab: Story = {
  args: {
    preview: { ...sheetPreview, tab: 'Rules', columns: null, labels: {}, weeks: 0, error: 'This tab needs one header row that names all seven weekdays, and a column with the first day of each week.' },
  },
};
