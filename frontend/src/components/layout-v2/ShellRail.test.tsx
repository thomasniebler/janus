import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ShellRail } from './ShellRail';
import { ShellRailsContext } from './shellRailsContext';

describe('ShellRail', () => {
  it('renders the fallback where the shell offers no sidebar', () => {
    render(
      <ShellRail side="left" fallback={<p>Inline</p>}>
        <p>Docked</p>
      </ShellRail>
    );

    expect(screen.getByText('Inline')).toBeInTheDocument();
    expect(screen.queryByText('Docked')).not.toBeInTheDocument();
  });

  it('portals into the sidebar of its side and not into the other one', () => {
    const left = document.createElement('div');
    const right = document.createElement('div');
    document.body.append(left, right);

    render(
      <ShellRailsContext.Provider value={{ left, right }}>
        <ShellRail side="right" fallback={<p>Inline</p>}>
          <p>Docked</p>
        </ShellRail>
      </ShellRailsContext.Provider>
    );

    expect(right).toHaveTextContent('Docked');
    expect(left).toBeEmptyDOMElement();
    expect(screen.queryByText('Inline')).not.toBeInTheDocument();
    left.remove();
    right.remove();
  });
});
