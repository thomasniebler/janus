import type { Meta, StoryObj } from '@storybook/react';
import { emptyPreview, sheetFiles, sheetPreview } from '../../../test/coachFixtures';
import { withQueryData } from '../../../test/storybookQueryClient';
import { SheetPicker } from './SheetPicker';

const meta = {
  title: 'Features/Coaches/SheetPicker',
  component: SheetPicker,
  decorators: [
    withQueryData((client) => {
      client.setQueryData(['coach-sheets', ''], sheetFiles);
      client.setQueryData(['coach-sheet', 'example', null], sheetPreview);
      client.setQueryData(['coach-sheet', 'budget', null], emptyPreview);
    }),
  ],
  args: { preview: null, onChange: () => {} },
} satisfies Meta<typeof SheetPicker>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The latest sheets, and which of them hold a plan. */
export const LatestSheets: Story = {};

export const PlanFound: Story = { args: { preview: sheetPreview } };

export const NoPlanInThisTab: Story = {
  args: {
    preview: emptyPreview,
  },
};
