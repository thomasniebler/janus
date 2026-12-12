import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { act } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { characterApi, conversationApi } from '../../api';
import { ChatSessionProvider } from '../../contexts/ChatSessionContext';
import { chatDraftStorageKey, useChatSession } from '../../contexts/chatSession';
import { setSpeechEngine, type RecognitionHandlers, type SpeechEngine } from '../../lib/speech/speechEngine';
import { FakeWebSocket } from '../../test/storybookQueryClient';
import { ChatInput } from './ChatInput';

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

/** The transcript as plain lines, so a test can check what the user sees and in which order. */
const Transcript = () => {
  const { messages } = useChatSession();
  return (
    <ol aria-label="Transcript">
      {messages.map((message, index) => (
        <li key={index}>{`${message.role}: ${message.content}`}</li>
      ))}
    </ol>
  );
};

const renderInput = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ChatSessionProvider userId={1}>
        <Transcript />
        <ChatInput characterName="Janus" />
      </ChatSessionProvider>
    </QueryClientProvider>
  );

const socket = () => FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
const sent = () => socket().sent.map((frame) => JSON.parse(frame));
const emit = (...frames: string[]) => act(() => frames.forEach((frame) => socket().emit(frame)));
const transcript = () => within(screen.getByRole('list', { name: 'Transcript' })).queryAllByRole('listitem').map((item) => item.textContent);
const input = () => screen.getByRole('textbox', { name: 'Message' });

/** A speech engine whose listening and speaking the test drives. */
class FakeSpeech implements SpeechEngine {
  id = 'fake';
  canListen = true;
  canSpeak = true;
  privacyNote = 'Fake speech: nothing leaves the test.';
  sessions: { handlers: RecognitionHandlers; continuous: boolean; aborted: boolean }[] = [];
  spoken: { text: string; onEnd?: () => void }[] = [];
  cancelled = 0;

  listen = vi.fn((options: { continuous: boolean }, handlers: RecognitionHandlers) => {
    const session = { handlers, continuous: options.continuous, aborted: false };
    this.sessions.push(session);
    return {
      stop: () => handlers.onEnd(),
      abort: () => {
        session.aborted = true;
      },
    };
  });
  speak = (text: string, _lang: string, onEnd?: () => void) => {
    this.spoken.push({ text, onEnd });
  };
  cancelSpeech = () => {
    this.cancelled += 1;
    const pending = this.spoken;
    this.spoken = [];
    pending.forEach((utterance) => utterance.onEnd?.());
  };
  /** The user says `text` and pauses. */
  say(text: string) {
    const session = this.sessions[this.sessions.length - 1];
    act(() => {
      session.handlers.onInterim?.(text.slice(0, 4));
      session.handlers.onFinal(text);
      session.handlers.onEnd();
    });
  }
  finishSpeaking() {
    act(() => {
      const pending = this.spoken;
      this.spoken = [];
      pending.forEach((utterance) => utterance.onEnd?.());
    });
  }
}

let speech: FakeSpeech;

beforeEach(() => {
  window.sessionStorage.clear();
  FakeWebSocket.instances = [];
  vi.stubGlobal('WebSocket', FakeWebSocket as unknown as typeof WebSocket);
  vi.mocked(conversationApi.list).mockResolvedValue({ data: [] } as never);
  vi.mocked(characterApi.get).mockResolvedValue({ data: { name: 'Janus' } } as never);
  speech = new FakeSpeech();
  setSpeechEngine(speech);
});

afterEach(() => {
  setSpeechEngine(null);
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

const ready = async () => {
  renderInput();
  await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
};

describe('ChatInput', () => {
  it('stays usable while Janus replies: a message queues and is sent when the reply ends', async () => {
    const user = userEvent.setup();
    await ready();
    await user.type(input(), 'First{Enter}');
    emit('__START__', 'Working on it');

    expect(input()).toBeEnabled();
    expect(screen.getByRole('status')).toHaveTextContent('Janus is replying…');
    await user.type(input(), 'Second{Enter}');

    expect(sent().map((frame) => frame.text)).toEqual(['First']);
    const queue = screen.getByRole('list', { name: 'Queued messages' });
    expect(within(queue).getByText('Second')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Queue message' })).toBeInTheDocument();

    emit('__END__');
    expect(sent().map((frame) => frame.text)).toEqual(['First', 'Second']);
    expect(sent()[1].page_context).toBeDefined();
    expect(screen.queryByRole('list', { name: 'Queued messages' })).not.toBeInTheDocument();
    expect(transcript()).toEqual(['user: First', 'assistant: Working on it', 'user: Second']);
  });

  it('lets a queued message be edited back into the input or removed', async () => {
    const user = userEvent.setup();
    await ready();
    await user.type(input(), 'Go{Enter}');
    emit('__START__');
    await user.type(input(), 'Keep me{Enter}');
    await user.type(input(), 'Drop me{Enter}');

    await user.click(screen.getByRole('button', { name: 'Remove queued message: Drop me' }));
    await user.click(screen.getByRole('button', { name: 'Edit queued message: Keep me' }));
    expect(input()).toHaveValue('Keep me');
    expect(screen.queryByRole('list', { name: 'Queued messages' })).not.toBeInTheDocument();

    emit('__END__');
    expect(sent().map((frame) => frame.text)).toEqual(['Go']);
  });

  it('sends a queued message into the running reply and shows it where the reply read it', async () => {
    const user = userEvent.setup();
    await ready();
    await user.type(input(), 'Plan my week{Enter}');
    emit('__START__', 'Looking at your calendar. ');
    await user.type(input(), 'Skip Friday{Enter}');
    expect(sent()).toHaveLength(1);

    await user.click(screen.getByRole('button', { name: /Send now/ }));
    const steer = sent()[1];
    expect(steer).toMatchObject({ type: 'steer', text: 'Skip Friday' });
    expect(screen.getByText('Adding to the current reply…')).toBeInTheDocument();

    emit(`__STEERED__:${JSON.stringify({ id: steer.id, mode: 'inline' })}`, 'Friday is free now.');
    expect(transcript()).toEqual([
      'user: Plan my week',
      'user: Skip Friday',
      'assistant: Looking at your calendar. Friday is free now.',
    ]);
    expect(screen.queryByRole('list', { name: 'Queued messages' })).not.toBeInTheDocument();
  });

  it('waits for a message the reply did not reach before sending the rest of the queue', async () => {
    const user = userEvent.setup();
    await ready();
    await user.type(input(), 'One{Enter}');
    emit('__START__', 'Done.');
    await user.type(input(), 'Two{Enter}');
    await user.type(input(), 'Three{Enter}');
    await user.click(screen.getAllByRole('button', { name: /Send now/ })[0]);
    const steerId = sent()[1].id;

    emit('__END__');
    // "Two" runs next on the backend, so "Three" still waits.
    expect(sent().map((frame) => frame.type)).toEqual(['message', 'steer']);
    emit(`__STEERED__:${JSON.stringify({ id: steerId, mode: 'next' })}`, '__START__', 'Two done.', '__END__');
    expect(sent().map((frame) => frame.text)).toEqual(['One', 'Two', 'Three']);
    expect(transcript()).toEqual(['user: One', 'assistant: Done.', 'user: Two', 'assistant: Two done.', 'user: Three']);
  });

  it('stops the running reply', async () => {
    const user = userEvent.setup();
    await ready();
    await user.type(input(), 'Long story{Enter}');
    emit('__START__', '__TOOL_EVENT__:' + JSON.stringify({ call_id: 'c1', tool_id: 'mail', tool_name: 'search_emails', phase: 'start' }));
    expect(screen.getByRole('status')).toHaveTextContent('Janus is using search emails…');

    await user.click(screen.getByRole('button', { name: 'Stop reply' }));
    expect(sent()[1]).toEqual({ type: 'stop' });
    expect(screen.getByRole('status')).toHaveTextContent('Stopping after search emails finishes…');
    expect(screen.getByRole('button', { name: 'Stop reply' })).toBeDisabled();

    emit('\n\n_Stopped._', '__STOPPED__', '__END__');
    expect(screen.queryByRole('button', { name: 'Stop reply' })).not.toBeInTheDocument();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('keeps the draft across a reload of the tab', async () => {
    const user = userEvent.setup();
    await ready();
    await user.type(input(), 'Half a thought');
    expect(window.sessionStorage.getItem(chatDraftStorageKey(1))).toBe('Half a thought');
  });

  it('sends with Enter and breaks the line with Shift+Enter', async () => {
    const user = userEvent.setup();
    await ready();
    await user.type(input(), 'Line one{Shift>}{Enter}{/Shift}Line two{Enter}');
    expect(sent()[0].text).toBe('Line one\nLine two');
  });

  it('dictates into the draft', async () => {
    const user = userEvent.setup();
    await ready();
    await user.type(input(), 'Note:');
    await user.click(screen.getByRole('button', { name: 'Dictate' }));
    expect(speech.sessions[0].continuous).toBe(true);
    act(() => speech.sessions[0].handlers.onFinal('buy milk'));
    act(() => speech.sessions[0].handlers.onEnd());
    expect(input()).toHaveValue('Note: buy milk');
    expect(sent()).toEqual([]);
  });
});

describe('Talk mode', () => {
  it('listens, sends what was said as voice, reads the reply aloud, and listens again', async () => {
    const user = userEvent.setup();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Talk to Janus' }));
    const panel = screen.getByRole('region', { name: 'Talk mode' });
    expect(within(panel).getByText('Listening…')).toBeInTheDocument();
    expect(within(panel).getByText(speech.privacyNote)).toBeInTheDocument();
    expect(speech.sessions[0].continuous).toBe(false);

    speech.say("What's on today?");
    expect(sent()[0]).toMatchObject({ type: 'message', text: "What's on today?", input_mode: 'voice' });
    expect(within(panel).getByText('Thinking…')).toBeInTheDocument();

    emit('__START__', 'You have **two** meetings. The first ');
    expect(speech.spoken.map((utterance) => utterance.text)).toEqual(['You have two meetings.']);
    expect(within(panel).getByText('Janus is speaking…')).toBeInTheDocument();
    emit('is at nine.', '__END__');
    expect(speech.spoken.map((utterance) => utterance.text)).toEqual(['You have two meetings.', 'The first is at nine.']);
    expect(speech.sessions).toHaveLength(1); // the microphone stays off while Janus speaks

    speech.finishSpeaking();
    expect(speech.sessions).toHaveLength(2);
    expect(within(panel).getByText('Listening…')).toBeInTheDocument();
  });

  it('interrupting stops Janus speaking and the running reply, then listens', async () => {
    const user = userEvent.setup();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Talk to Janus' }));
    speech.say('Tell me everything');
    emit('__START__', 'This will take a while. ');

    await user.click(screen.getByRole('button', { name: 'Interrupt' }));
    expect(sent()[1]).toEqual({ type: 'stop' });
    expect(speech.cancelled).toBeGreaterThan(0);
    expect(speech.sessions).toHaveLength(2);
    emit('More text. ', '__STOPPED__', '__END__');
    expect(speech.spoken).toEqual([]); // the rest of the stopped reply is not read out
  });

  it('pauses after a few silent rounds and ends back in the input', async () => {
    const user = userEvent.setup();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Talk to Janus' }));
    for (let round = 0; round < 3; round += 1) act(() => speech.sessions[speech.sessions.length - 1].handlers.onEnd());
    expect(screen.getByText('Paused')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'End talk mode' }));
    expect(input()).toBeInTheDocument();
    expect(sent()).toEqual([]);
  });

  it('explains a blocked microphone', async () => {
    const user = userEvent.setup();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Talk to Janus' }));
    act(() => speech.sessions[0].handlers.onError?.('not-allowed'));
    expect(screen.getByText(/Allow microphone access/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Talk' })).toBeInTheDocument();
  });

  it('is not offered where the browser cannot listen', async () => {
    speech.canListen = false;
    await ready();
    expect(screen.queryByRole('button', { name: 'Talk to Janus' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Dictate' })).not.toBeInTheDocument();
  });
});
