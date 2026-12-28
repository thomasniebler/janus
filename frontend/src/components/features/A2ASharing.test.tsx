import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ToolPicker } from './A2ASharing';

describe('ToolPicker', () => {
  it('leaves out a tool without an account, unless it is already shared and must stay removable', () => {
    const tools = [
      { id: 'mail', name: 'Read mail', available: true },
      { id: 'microsoft.mail', name: 'Read Outlook mail', available: false },
      { id: 'drive', name: 'Read Google Drive', available: false },
    ];
    render(<ToolPicker tools={tools} selected={['drive']} onChange={() => {}} legend="What it may read" />);

    expect(screen.getByRole('checkbox', { name: /Read mail/ })).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: /Read Google Drive/ })).toBeChecked();
    expect(screen.queryByRole('checkbox', { name: /Outlook/ })).not.toBeInTheDocument();
  });
});
