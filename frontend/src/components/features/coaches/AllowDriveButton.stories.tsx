import type { Meta, StoryObj } from '@storybook/react';
import { withQueryData } from '../../../test/storybookQueryClient';
import { AllowDriveButton } from './AllowDriveButton';

const meta = {
  title: 'Features/Coaches/AllowDriveButton',
  component: AllowDriveButton,
  decorators: [withQueryData()],
} satisfies Meta<typeof AllowDriveButton>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {};
