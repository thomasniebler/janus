import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RunReliabilityTiles } from './RunReliabilityTiles';
import { makeStatsSample } from './statsFixtures';

const triggers = makeStatsSample(7).triggers;

describe('RunReliabilityTiles', () => {
  it('shows how many follow-ups were completed and how many interrupted runs recovered', () => {
    render(<RunReliabilityTiles triggers={triggers} />);

    expect(screen.getByTestId('stat-Follow-ups completed')).toHaveTextContent('9 of 12');
    expect(screen.getByTestId('stat-Follow-ups completed')).toHaveTextContent('90% of those that ended · 1 given up · 1 cancelled · 1 still to come');
    expect(screen.getByTestId('stat-Interrupted runs recovered')).toHaveTextContent('4 of 6');
    expect(screen.getByTestId('stat-Interrupted runs recovered')).toHaveTextContent('67% of those that ended · 2 given up · 0 still trying · 1 tried again by hand');
  });

  it('says so when there is nothing to count', () => {
    render(
      <RunReliabilityTiles
        triggers={{
          ...triggers,
          follow_ups: { scheduled: 0, completed: 0, given_up: 0, cancelled: 0, pending: 0, completion_rate: null },
          interrupted: { runs: 0, recovered: 0, given_up: 0, cancelled: 0, pending: 0, retried_by_hand: 0, recovery_rate: null },
        }}
      />,
    );

    expect(screen.getByTestId('stat-Follow-ups completed')).toHaveTextContent('None set');
    expect(screen.getByTestId('stat-Interrupted runs recovered')).toHaveTextContent('None interrupted');
  });

  it('shows no rate while interrupted runs are still trying', () => {
    render(
      <RunReliabilityTiles
        triggers={{ ...triggers, interrupted: { runs: 2, recovered: 0, given_up: 0, cancelled: 0, pending: 2, retried_by_hand: 0, recovery_rate: null } }}
      />,
    );
    expect(screen.getByTestId('stat-Interrupted runs recovered')).toHaveTextContent('0 of 2');
    expect(screen.getByTestId('stat-Interrupted runs recovered')).toHaveTextContent('n/a of those that ended');
  });

  it('renders nothing for a server that does not report the numbers', () => {
    const { container } = render(<RunReliabilityTiles triggers={{ ...triggers, follow_ups: undefined, interrupted: undefined }} />);
    expect(container).toBeEmptyDOMElement();
  });
});
