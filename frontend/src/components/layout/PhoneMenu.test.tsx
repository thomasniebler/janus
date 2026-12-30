import { composeStories } from '@storybook/react';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { renderStory } from '../../test/storybookTestUtils';
import * as stories from './PhoneMenu.stories';

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const { NothingWaits, Open } = composeStories(stories);

describe('PhoneMenu', () => {
  it('counts what waits on the other pages and leads there', async () => {
    const { container } = renderStory(Open);
    await Open.play?.({ canvasElement: container });

    await userEvent.setup().click(screen.getByRole('link', { name: /Settings/ }));
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
  });

  it('closes with Escape, a press beside it, and after one of its actions', async () => {
    renderStory(Open);
    const user = userEvent.setup();
    const open = () => user.click(screen.getByRole('button', { name: 'Menu' }));
    for (const close of [
      () => user.keyboard('{Escape}'),
      () => user.click(document.body),
      () => user.click(screen.getByRole('button', { name: 'Submit idea' })),
    ]) {
      await open();
      expect(screen.getByRole('navigation', { name: 'Primary' })).toBeInTheDocument();
      await close();
      expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
    }
  });

  it('shows no number when nothing waits, and logs out', async () => {
    const { authApi } = await import('../../api');
    renderStory(NothingWaits);
    expect(screen.queryByTestId('nav-badge')).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Menu' }));
    await user.click(screen.getByRole('button', { name: 'Logout' }));
    expect(authApi.logout).toHaveBeenCalled();
  });
});
