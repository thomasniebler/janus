import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { BUTTON_CLASS } from '../ui-blocks/answerButtons';
import { OpenArtifact } from './OpenArtifact';

const meta = {
  title: 'Features/Artifacts/OpenArtifact',
  component: OpenArtifact,
  args: { id: 51, label: 'Open Quote comparison', className: `${BUTTON_CLASS} inline-flex items-center` },
  decorators: [(Story) => <MemoryRouter>{Story()}</MemoryRouter>],
} satisfies Meta<typeof OpenArtifact>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Without a panel beside the chat, it leads to the artifact's page. */
export const AsLink: Story = {};
