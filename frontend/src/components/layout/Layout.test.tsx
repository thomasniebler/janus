import { vi } from 'vitest';

import { describeShellChatPlacement } from '../../test/shellChatPlacement';
import { describeShellNavBadge } from '../../test/shellNavBadge';
import Layout from './Layout';

vi.mock('../features/BriefingChat', () => ({
  BriefingChat: () => <div>Mock briefing chat</div>,
}));

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

// The owl's mood reads vacation mode. Under `isolate: false`, loading `useVacation` here with the
// real client would leave it bound to that client and break Vacation.test.tsx.
vi.mock('../../lib/vacationApi', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

describeShellChatPlacement('Layout (UIv1)', Layout);
describeShellNavBadge('Layout (UIv1)', Layout);
