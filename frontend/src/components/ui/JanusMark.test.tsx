import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { UIVersionProvider } from '../../contexts/UIVersionContext';
import { UI_VERSION_ICONS } from '../../contexts/uiVersion';
import { JanusMark } from './JanusMark';

describe('JanusMark', () => {
  it('is decorative unless it gets a label', () => {
    const { container } = render(<JanusMark size={24} />);
    const img = container.querySelector('img');
    expect(img).toHaveAttribute('src', UI_VERSION_ICONS.v1);
    expect(img).toHaveAttribute('alt', '');
    expect(img).toHaveAttribute('aria-hidden', 'true');
    expect(img).toHaveAttribute('width', '24');
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('exposes its label when it stands alone', () => {
    render(<JanusMark label="Janus" />);
    expect(screen.getByRole('img', { name: 'Janus' })).toBeInTheDocument();
  });

  it('follows the active shell', () => {
    render(
      <UIVersionProvider initialUIVersion="v3">
        <JanusMark label="Janus" />
      </UIVersionProvider>
    );
    expect(screen.getByRole('img', { name: 'Janus' })).toHaveAttribute('src', UI_VERSION_ICONS.v3);
  });

  it('can pin a shell', () => {
    render(
      <UIVersionProvider initialUIVersion="v3">
        <JanusMark label="Janus" version="v2" />
      </UIVersionProvider>
    );
    expect(screen.getByRole('img', { name: 'Janus' })).toHaveAttribute('src', UI_VERSION_ICONS.v2);
  });
});
