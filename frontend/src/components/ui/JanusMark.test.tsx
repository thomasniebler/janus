import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { JANUS_MARK_SRC, JanusMark } from './JanusMark';

describe('JanusMark', () => {
  it('is decorative unless it gets a label', () => {
    const { container } = render(<JanusMark size={24} />);
    const img = container.querySelector('img');
    expect(img).toHaveAttribute('src', JANUS_MARK_SRC);
    expect(img).toHaveAttribute('alt', '');
    expect(img).toHaveAttribute('aria-hidden', 'true');
    expect(img).toHaveAttribute('width', '24');
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('exposes its label when it stands alone', () => {
    render(<JanusMark label="Janus" />);
    expect(screen.getByRole('img', { name: 'Janus' })).toHaveAttribute('src', JANUS_MARK_SRC);
  });
});
