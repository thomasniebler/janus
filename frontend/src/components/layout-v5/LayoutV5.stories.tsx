import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import type { User } from '../../types';
import { withChatSession } from '../../test/storybookChatSession';
import { LongTranscriptChatPage } from '../../test/storybookLongTranscript';
import { withFakeWebSocket, withQueryData } from '../../test/storybookQueryClient';
import { vacationOff } from '../../test/vacationFixtures';
import LayoutV5 from './LayoutV5';

const currentUser: User = {
  id: 1,
  username: 'janus-admin',
  is_admin: true,
  google_linked: false,
  ui_version: 'v5',
};

// The chat session opens its /ws/chat socket on mount; withFakeWebSocket keeps that
// socket inside the static Storybook preview, which has no backend to connect to.
const seedEmptyChat = (queryClient: QueryClient) => {
  queryClient.setQueryData(['conversations'], []);
  queryClient.setQueryData(['waiting'], { items: [], tidying: [] });
  queryClient.setQueryData(['dashboard', 'schedule'], []);
  queryClient.setQueryData(['dashboard', 'tasks'], []);
  queryClient.setQueryData(['vacation'], vacationOff);
};

const meta = {
  title: 'LayoutV5/LayoutV5',
  component: LayoutV5,
  args: {
    currentUser,
    children: (
      <div>
        <h1 className="text-2xl font-semibold">Automations</h1>
        <p className="mt-2 text-v5-muted">Page content between the pages on the left and the chat on the right.</p>
      </div>
    ),
  },
  decorators: [withChatSession(), withFakeWebSocket(), withQueryData(seedEmptyChat)],
  // The shell's `uiv5:` variants key off `.ui-v5`, which the app puts on <html>.
  render: (args) => (
    <div className="ui-v5">
      <MemoryRouter initialEntries={['/automations']}>
        <LayoutV5 {...args} />
      </MemoryRouter>
    </div>
  ),
  parameters: { layout: 'fullscreen' },
} satisfies Meta<typeof LayoutV5>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {};

/** On the /chat page the chat is the page: no column beside it and no button to fold one. */
export const ChatRoute: Story = {
  render: (args) => (
    <div className="ui-v5">
      <MemoryRouter initialEntries={['/chat']}>
        <LayoutV5 {...args} />
      </MemoryRouter>
    </div>
  ),
};

/** The /chat page with a transcript much taller than the viewport: only the transcript scrolls. */
export const ChatPageLongTranscript: Story = {
  render: (args) => (
    <div className="ui-v5">
      <MemoryRouter initialEntries={['/chat']}>
        <LayoutV5 {...args}>
          <LongTranscriptChatPage />
        </LayoutV5>
      </MemoryRouter>
    </div>
  ),
};

/** A phone: the pages in one row under the owl, and no chat under the page. */
export const Phone: Story = {
  parameters: { viewport: { defaultViewport: 'mobile1' } },
};
