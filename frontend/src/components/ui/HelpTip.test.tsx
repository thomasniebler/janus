import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { HelpTip } from './HelpTip';
import { Input } from './Input';
import { Modal } from './Modal';

const button = () => screen.getByRole('button', { name: 'Help: Secret' });

describe('HelpTip', () => {
  it('shows the text only after a press and hides it on the next one', async () => {
    const user = userEvent.setup();
    render(<HelpTip label="Secret">Copy it now.</HelpTip>);
    expect(button()).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Copy it now.')).not.toBeInTheDocument();

    await user.click(button());
    expect(screen.getByText('Copy it now.')).toBeInTheDocument();
    expect(button()).toHaveAttribute('aria-expanded', 'true');

    await user.click(button());
    expect(screen.queryByText('Copy it now.')).not.toBeInTheDocument();
  });

  it('closes on a press elsewhere but not on one inside', async () => {
    const user = userEvent.setup();
    render(
      <>
        <HelpTip label="Secret">Copy it now.</HelpTip>
        <p>Elsewhere</p>
      </>,
    );
    await user.click(button());
    await user.click(screen.getByText('Copy it now.'));
    expect(screen.getByText('Copy it now.')).toBeInTheDocument();

    await user.click(screen.getByText('Elsewhere'));
    expect(screen.queryByText('Copy it now.')).not.toBeInTheDocument();
  });

  it('closes on Escape without closing the dialog around it', async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(
      <Modal isOpen onClose={onClose} title="Pair">
        <HelpTip label="Secret">Copy it now.</HelpTip>
      </Modal>,
    );
    await user.click(button());
    await user.keyboard('{Escape}');
    expect(screen.queryByText('Copy it now.')).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();

    await user.keyboard('{Escape}');
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('stands beside a field label without becoming part of the field name', () => {
    render(<Input label="Secret" help="Copy it now." />);
    expect(screen.getByLabelText('Secret')).toBe(screen.getByRole('textbox', { name: 'Secret' }));
    expect(button()).toBeInTheDocument();
  });
});
