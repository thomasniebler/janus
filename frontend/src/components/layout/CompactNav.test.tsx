import { composeStories } from '@storybook/react';
import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderStory } from '../../test/storybookTestUtils';
import * as stories from './CompactNav.stories';

const { Default, WithBadges } = composeStories(stories);

describe('CompactNav', () => {
  it('links every page by its full name and marks the current one', () => {
    renderStory(Default);

    const links = screen.getAllByRole('link');
    expect(links.map((link) => link.getAttribute('href'))).toEqual([
      '/', '/chat', '/memory', '/tasks', '/planner', '/emails', '/settings', '/docs',
    ]);
    expect(screen.getByRole('link', { name: 'Memory & Knowledge' })).not.toHaveAttribute('aria-current');
    expect(screen.getByRole('link', { name: 'Chat' })).toHaveAttribute('aria-current', 'page');
  });

  it('shows the counts of waiting items', () => {
    renderStory(WithBadges);

    expect(screen.getByLabelText('1 new conversation from Janus').closest('a')).toHaveAttribute('href', '/chat');
    expect(screen.getByLabelText('120 suggested automations awaiting review')).toHaveTextContent('99+');
  });
});
