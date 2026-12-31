import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import type { User } from '../../types';
import { withChatSession } from '../../test/storybookChatSession';
import { LongTranscriptChatPage } from '../../test/storybookLongTranscript';
import { withFakeWebSocket, withQueryData } from '../../test/storybookQueryClient';
import { vacationOff } from '../../test/vacationFixtures';
import LayoutV4 from './LayoutV4';

const currentUser: User = {
  id: 1,
  username: 'janus-admin',
  is_admin: true,
  google_linked: false,
  ui_version: 'v4',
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
  title: 'LayoutV4/LayoutV4',
  component: LayoutV4,
  args: {
    currentUser,
    children: (
      <div>
        <h1 className="text-3xl font-semibold">Automations</h1>
        <p className="mt-2 text-v4-ink-muted">Page content on the sheet the owl looks over.</p>
      </div>
    ),
  },
  decorators: [withChatSession(), withFakeWebSocket(), withQueryData(seedEmptyChat)],
  render: (args) => (
    <div className="ui-v4">
      <MemoryRouter initialEntries={['/automations']}>
        <LayoutV4 {...args} />
      </MemoryRouter>
    </div>
  ),
  parameters: { layout: 'fullscreen' },
} satisfies Meta<typeof LayoutV4>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {};

/** On the full-width /chat page the shell renders no bar that opens the chat (JAN-248). */
export const ChatRoute: Story = {
  render: (args) => (
    <div className="ui-v4">
      <MemoryRouter initialEntries={['/chat']}>
        <LayoutV4 {...args} />
      </MemoryRouter>
    </div>
  ),
};

/**
 * The /chat page with a transcript much taller than the viewport (JAN-273): only
 * the conversation history scrolls, and the navigation stays below it.
 */
export const ChatPageLongTranscript: Story = {
  render: (args) => (
    // The shell's `uiv4:` variants key off `.ui-v4`, which the app puts on <html>.
    <div className="ui-v4">
      <MemoryRouter initialEntries={['/chat']}>
        <LayoutV4 {...args}>
          <LongTranscriptChatPage />
        </LayoutV4>
      </MemoryRouter>
    </div>
  ),
};
