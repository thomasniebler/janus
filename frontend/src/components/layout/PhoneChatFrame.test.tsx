import { composeStories } from '@storybook/react';
import { screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { renderStory } from '../../test/storybookTestUtils';
import * as stories from './PhoneChatFrame.stories';

const { Default } = composeStories(stories);

/** The part of the screen the keyboard and a pinch leave visible. */
const visible = (area: { height: number; offsetTop: number; scale?: number }) => {
  const viewport = Object.assign(new EventTarget(), { scale: 1, ...area });
  vi.stubGlobal('visualViewport', viewport);
  return viewport;
};

describe('PhoneChatFrame', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('stays above the keyboard, which covers the page without resizing it', () => {
    const viewport = visible({ height: 844, offsetTop: 0 });
    renderStory(Default);
    const frame = screen.getByTestId('phone-chat');
    expect(frame).toHaveStyle({ height: '844px', top: '0px' });

    Object.assign(viewport, { height: 508, offsetTop: 120 }).dispatchEvent(new Event('resize'));
    expect(frame).toHaveStyle({ height: '508px', top: '120px' });
  });

  it('keeps its size while the user zooms in', () => {
    const viewport = visible({ height: 844, offsetTop: 0 });
    renderStory(Default);
    Object.assign(viewport, { height: 422, offsetTop: 200, scale: 2 }).dispatchEvent(new Event('resize'));
    expect(screen.getByTestId('phone-chat')).toHaveStyle({ height: '844px', top: '0px' });
  });
});
