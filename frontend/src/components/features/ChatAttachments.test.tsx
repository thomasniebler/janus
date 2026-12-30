import { composeStories } from '@storybook/react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import * as stories from './ChatAttachments.stories';

const { Draft, Sent, MissingImage } = composeStories(stories);

describe('ChatAttachments', () => {
  it.each([
    ['Draft', Draft],
    ['Sent', Sent],
  ])('%s', async (_name, Story) => {
    const { container } = render(<Story />);
    await Story.play?.({ canvasElement: container });
  });

  it('shows an image and names it once it does not load', () => {
    render(<MissingImage />);
    const image = screen.getByRole('img', { name: 'boiler.jpg' });
    expect(image).toHaveAttribute('src', expect.stringMatching(/\/api\/chat\/attachments\/gone$/));
    fireEvent.error(image);
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    expect(screen.getByText('boiler.jpg')).toBeInTheDocument();
  });
});
