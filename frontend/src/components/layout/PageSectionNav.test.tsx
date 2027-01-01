import { composeStories } from '@storybook/react';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { stubMatchMedia } from '../../test/matchMedia';
import { renderStory } from '../../test/storybookTestUtils';
import * as stories from './PageSectionNav.stories';

const { Default, MonitoringFocused, Rail } = composeStories(stories);

describe('PageSectionNav', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('titles its groups in the sidebar only, so the bar needs no row per group', () => {
    const { unmount } = renderStory(Rail);
    expect(screen.getByText('Workspace')).toBeInTheDocument();
    expect(screen.getByText('Monitoring')).toBeInTheDocument();
    unmount();

    renderStory(MonitoringFocused);
    expect(screen.queryByText('Workspace')).not.toBeInTheDocument();
    expect(screen.getAllByRole('tab')).toHaveLength(5);
    expect(screen.getByRole('tab', { name: /system status/i })).toHaveAttribute('aria-selected', 'true');
  });

  it('moves focus and reports the next tab when using keyboard navigation', async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    renderStory(Default, { onSelect });

    const accountsTab = screen.getByRole('tab', { name: /email accounts/i });
    accountsTab.focus();

    await user.keyboard('{ArrowRight}');

    expect(onSelect).toHaveBeenCalledWith('security');
    expect(screen.getByRole('tab', { name: /security/i })).toHaveFocus();
  });

  it('folds into one button on a phone and closes again after a choice', async () => {
    stubMatchMedia(true);
    const user = userEvent.setup();
    const onSelect = vi.fn();
    renderStory(MonitoringFocused, { onSelect });
    const button = screen.getByRole('button', { name: /system status/i });
    expect(button).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('tab')).not.toBeInTheDocument();

    await user.click(button);
    await user.click(screen.getByRole('tab', { name: /email accounts/i }));

    expect(onSelect).toHaveBeenCalledWith('accounts');
    expect(screen.queryByRole('tab')).not.toBeInTheDocument();
  });
});
