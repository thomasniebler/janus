import { render, screen, waitFor } from '@testing-library/react';
import { act } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BriefingWidget } from './BriefingWidget';

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];

  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  janusIntentionalClose?: boolean;
  url: string;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }

  close() {
    this.onclose?.();
  }

  emit(data: string) {
    this.onmessage?.({ data } as MessageEvent);
  }
}

describe('BriefingWidget', () => {
  beforeEach(() => {
    FakeWebSocket.instances = [];
    vi.stubGlobal('WebSocket', FakeWebSocket as unknown as typeof WebSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('shows the briefing that today\'s run wrote, without starting a run', async () => {
    render(<BriefingWidget />);

    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));

    act(() => {
      FakeWebSocket.instances[0].emit('__START__');
      FakeWebSocket.instances[0].emit('## Topic Threads\n- **Hiring pipeline** needs attention today.');
      FakeWebSocket.instances[0].emit('__END__');
    });

    expect(new URL(FakeWebSocket.instances[0].url).searchParams.get('existing')).toBe('1');
    expect(new URL(FakeWebSocket.instances[0].url).searchParams.get('refresh')).toBeNull();
    expect(await screen.findByRole('heading', { name: 'Topic Threads' })).toBeInTheDocument();
    expect(screen.getByText('Hiring pipeline')).toBeInTheDocument();
  });

  // The icon-only refresh button had no accessible name (found by the JAN-220 e2e spec).
  it('names the refresh button and reruns the briefing with refresh=1', async () => {
    render(<BriefingWidget />);
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    act(() => {
      FakeWebSocket.instances[0].emit('__START__');
      FakeWebSocket.instances[0].emit('Today is calm.');
      FakeWebSocket.instances[0].emit('__END__');
    });

    act(() => screen.getByRole('button', { name: 'Refresh briefing' }).click());

    expect(FakeWebSocket.instances).toHaveLength(2);
    expect(new URL(FakeWebSocket.instances[1].url).searchParams.get('refresh')).toBe('1');
  });

  it('offers to write the briefing when none ran today', async () => {
    render(<BriefingWidget />);
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    act(() => {
      FakeWebSocket.instances[0].emit('__START__');
      FakeWebSocket.instances[0].emit('');
      FakeWebSocket.instances[0].emit('__END__');
    });

    expect(screen.getByText('No briefing yet today.')).toBeInTheDocument();
    act(() => screen.getByRole('button', { name: 'Write it now' }).click());

    expect(new URL(FakeWebSocket.instances[1].url).searchParams.get('refresh')).toBe('1');
  });

  it('folds a long briefing until asked for all of it', async () => {
    render(<BriefingWidget />);
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    act(() => {
      FakeWebSocket.instances[0].emit('__START__');
      FakeWebSocket.instances[0].emit('A long line about the day. '.repeat(40));
      FakeWebSocket.instances[0].emit('__END__');
    });

    const toggle = await screen.findByRole('button', { name: 'Show all' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    act(() => toggle.click());
    expect(screen.getByRole('button', { name: 'Show less' })).toHaveAttribute('aria-expanded', 'true');
  });

  it('says when the briefing could not be written and offers to retry', async () => {
    render(<BriefingWidget />);
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    act(() => FakeWebSocket.instances[0].emit('__ERROR__:Janus cannot reach the configured LLM provider.'));

    expect(screen.getByRole('alert')).toHaveTextContent('Janus cannot reach the configured LLM provider.');
    act(() => screen.getByRole('button', { name: 'Retry' }).click());
    expect(new URL(FakeWebSocket.instances[1].url).searchParams.get('refresh')).toBe('1');
  });
});
