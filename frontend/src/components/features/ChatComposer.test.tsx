import { composeStories } from '@storybook/react';
import { fireEvent, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { renderStory } from '../../test/storybookTestUtils';
import * as stories from './ChatComposer.stories';

const { Idle, WithFiles } = composeStories(stories);
const picture = new File(['x'], 'boiler.png', { type: 'image/png' });

describe('ChatComposer files', () => {
  it('takes picked, pasted and dropped files', async () => {
    const onAddFiles = vi.fn();
    renderStory(Idle, { onAddFiles });
    await userEvent.setup().upload(screen.getByLabelText('Images or documents'), picture);
    expect(onAddFiles).toHaveBeenLastCalledWith([picture]);

    const input = screen.getByRole('textbox', { name: 'Message' });
    fireEvent.paste(input, { clipboardData: { files: [picture], getData: () => '' } });
    fireEvent.drop(input, { dataTransfer: { files: [picture], types: ['Files'] } });
    expect(onAddFiles).toHaveBeenCalledTimes(3);
  });

  it('pastes the text of a copied table, not the picture that comes with it', () => {
    const onAddFiles = vi.fn();
    renderStory(Idle, { onAddFiles });
    fireEvent.paste(screen.getByRole('textbox', { name: 'Message' }), {
      clipboardData: { files: [picture], getData: () => 'a\tb' },
    });
    expect(onAddFiles).not.toHaveBeenCalled();
  });

  it('sends files without text, but waits for an upload', async () => {
    const onSend = vi.fn();
    const { rerender } = renderStory(WithFiles, { onSend });
    await userEvent.setup().click(screen.getByRole('button', { name: 'Send message' }));
    expect(onSend).toHaveBeenCalledTimes(1);

    rerender(<WithFiles onSend={onSend} draft="Look" files={[{ key: 'a', name: 'a.txt', status: 'uploading' }]} />);
    expect(screen.getByRole('button', { name: 'Send message' })).toBeDisabled();
    fireEvent.keyDown(screen.getByRole('textbox', { name: 'Message' }), { key: 'Enter' });
    expect(onSend).toHaveBeenCalledTimes(1);
  });
});
