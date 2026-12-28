import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SyncProblem } from './SyncProblem';

const PAGE = 'https://console.cloud.google.com/apis/api/tasks.googleapis.com/overview?project=123';

describe('SyncProblem', () => {
  it('turns the address of the enable page into a link', () => {
    render(<SyncProblem source="Google Tasks" message={`Enable it, then try again: ${PAGE}`} />);
    expect(screen.getByText('Google Tasks: Enable it, then try again.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Enable at Google' })).toHaveAttribute('href', PAGE);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('does not name the source twice', () => {
    render(<SyncProblem source="Google Tasks" message="The Google Tasks API is not enabled." />);
    expect(screen.getByText('The Google Tasks API is not enabled.')).toBeInTheDocument();
  });

  it.each(['https://example.org/x', 'https://console.cloud.google.com.evil.example/x', 'javascript:alert(1)'])(
    'does not link %s',
    (address) => {
      render(<SyncProblem message={`Go here: ${address}`} />);
      expect(screen.queryByRole('link')).not.toBeInTheDocument();
      expect(screen.getByText(`Go here: ${address}`)).toBeInTheDocument();
    }
  );
});
