import type { AxiosResponse } from 'axios';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { runRetryApi } from '../../../runRetryApi';
import type { RuntimeTrigger } from '../../../types';
import { RunRetryButton } from './RunRetryButton';
import { TriggerWidget } from './TriggerWidget';
import { TriggerWidgetList } from './TriggerWidgetList';
import { makeTrigger } from './triggerFixtures';

beforeEach(() => {
  vi.spyOn(runRetryApi, 'retry');
});
afterEach(() => vi.restoreAllMocks());

describe('RunRetryButton', () => {
  it('queues a run that was given up on and says so', async () => {
    vi.mocked(runRetryApi.retry).mockResolvedValue({ data: {} } as AxiosResponse<RuntimeTrigger>);
    const onRetried = vi.fn();
    render(<RunRetryButton trigger={{ trigger_id: 'run/1', status: 'exhausted' }} onRetried={onRetried} />);

    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));

    expect(runRetryApi.retry).toHaveBeenCalledWith('run/1');
    expect(await screen.findByTestId('run-retry-queued')).toHaveTextContent('Queued again.');
    expect(onRetried).toHaveBeenCalledOnce();
  });

  it('shows why the server refused and lets the user try once more', async () => {
    vi.mocked(runRetryApi.retry).mockRejectedValue({ response: { data: { detail: 'the automation of this run is switched off' } } });
    render(<RunRetryButton trigger={{ trigger_id: 'run-1', status: 'exhausted' }} />);

    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('the automation of this run is switched off');
    expect(screen.getByRole('button', { name: 'Try again' })).toBeEnabled();
  });

  it.each(['queued', 'running', 'waiting', 'completed', 'failed', 'cancelled'] as const)('shows nothing for a %s run', (status) => {
    const { container } = render(<RunRetryButton trigger={{ trigger_id: 'run-1', status }} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe('a run that was given up on, in the run list', () => {
  it('says why it is not tried again and offers Try again', () => {
    const run = makeTrigger('exhausted', 'scheduled', { ended_reason: 'Gave up after 3 attempts.', last_error: 'the provider did not answer' });
    render(<TriggerWidgetList triggers={[run, makeTrigger('completed', 'manual')]} widgetStyle="card" />);

    expect(screen.getByTestId('trigger-ended-reason')).toHaveTextContent('Gave up after 3 attempts.');
    expect(screen.getAllByRole('button', { name: 'Try again' })).toHaveLength(1);
  });

  it('shows no reason for a run without one', () => {
    render(<TriggerWidget trigger={makeTrigger('completed', 'manual')} />);
    expect(screen.queryByTestId('trigger-ended-reason')).not.toBeInTheDocument();
  });
});
