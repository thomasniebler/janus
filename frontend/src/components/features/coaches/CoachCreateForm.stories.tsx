import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { sheetFiles, sheetPreview } from '../../../test/coachFixtures';
import { withChatSession } from '../../../test/storybookChatSession';
import { withFakeWebSocket, withQueryData } from '../../../test/storybookQueryClient';
import { CoachCreateForm } from './CoachCreateForm';

const meta = {
  title: 'Features/Coaches/CoachCreateForm',
  component: CoachCreateForm,
  decorators: [
    (Story) => (
      <MemoryRouter>
        <Story />
      </MemoryRouter>
    ),
    withChatSession(),
    withFakeWebSocket(),
    withQueryData((client) => {
      client.setQueryData(['coach-sheets', ''], sheetFiles);
      client.setQueryData(['coach-sheet', 'example', null], sheetPreview);
    }),
  ],
  args: { googleConnected: true, driveAllowed: true, onClose: () => {} },
} satisfies Meta<typeof CoachCreateForm>;

export default meta;

type Story = StoryObj<typeof meta>;

export const ChooseASheet: Story = {};

/** Google Drive was not allowed yet. */
export const DriveNotAllowed: Story = { args: { driveAllowed: false } };

/** Without a Google account there is only the weekly plan. */
export const GoogleNotConnected: Story = { args: { googleConnected: false, driveAllowed: false } };
