import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import { parseTurnSources } from '../../contexts/chatFrames';
import { TurnSources } from './TurnSources';
import { turnSources } from './turnFixtures';

const view = (sources: Parameters<typeof TurnSources>[0]['sources']) =>
  render(
    <MemoryRouter>
      <TurnSources sources={sources} />
    </MemoryRouter>
  );

describe('TurnSources', () => {
  it('lists the facts and the finished work a reply looked up, each with a way to its source', () => {
    view(turnSources);
    const lists = within(screen.getByTestId('turn-sources')).getAllByRole('list');

    expect(lists[0]).toHaveTextContent('Works at the harbour');
    expect(screen.getByRole('link', { name: 'Open the chat I learned it in: Works at the harbour' })).toHaveAttribute('href', '/chat?conversation=4');
    expect(within(lists[0]).getByRole('link', { name: 'In my memory' })).toHaveAttribute('href', '/memory');
    expect(screen.getByRole('link', { name: 'Open the original: Heating repaired' })).toHaveAttribute('href', '/chat?conversation=30');
    expect(lists[1]).toHaveTextContent('Chose the blue sofa');
  });

  it('shows nothing when the reply looked nothing up', () => {
    view([]);
    expect(screen.queryByTestId('turn-sources')).not.toBeInTheDocument();
  });
});

describe('parseTurnSources', () => {
  it('keeps facts and history lines and drops what it does not know', () => {
    const raw = JSON.stringify([...turnSources, { kind: 'mail', id: 1, text: 'x' }, null, { kind: 'fact', id: 'a', text: 'y' }]);
    expect(parseTurnSources(raw)).toEqual(turnSources);
    expect(parseTurnSources('{"kind":"fact"}')).toEqual([]);
    expect(parseTurnSources('not json')).toEqual([]);
  });
});
