import type { Meta, StoryObj } from '@storybook/react';
import { withQueryData } from '../../../test/storybookQueryClient';
import { CoachCreateForm } from './CoachCreateForm';

const meta = {
  title: 'Features/Coaches/CoachCreateForm',
  component: CoachCreateForm,
  decorators: [withQueryData()],
  args: { googleConnected: true, driveAllowed: true, onClose: () => {} },
} satisfies Meta<typeof CoachCreateForm>;

export default meta;

type Story = StoryObj<typeof meta>;

export const ChooseASheet: Story = {};

/** Google Drive was not allowed yet. */
export const DriveNotAllowed: Story = { args: { driveAllowed: false } };

/** Without a Google account there is only the weekly plan. */
export const GoogleNotConnected: Story = { args: { googleConnected: false, driveAllowed: false } };
