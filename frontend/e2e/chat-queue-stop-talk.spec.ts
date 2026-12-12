import { type Locator, type Page } from '@playwright/test';
import { expect, test } from './fixtures';
import { deferred, trackChatSocketOpen, waitForOpenChatSocket } from './helpers';
import { isBriefingRequest, lastUserMessage, LLMStub, type StubReply, type StubRequest } from './llm-stub';

// The chat input never locks while Janus works (queue, Stop, sending a message into the
// running reply), and talk mode turns speech into voice messages and reads the reply
// aloud. Against the real backend: only the model's HTTP API is the stub (`llm-stub.ts`),
// so `websocket/chat.py`, the turn control and the LangChain agent all run for real.
// Talk mode replaces the browser's speech APIs with scripted fakes (`installFakeSpeech`).

const PLACEHOLDER = 'Ask a question...';

const replies =
  (chat: (request: StubRequest) => StubReply) =>
  (request: StubRequest): StubReply =>
    isBriefingRequest(request) ? { chunks: ['Stub briefing.'] } : chat(request);

const openChat = async (page: Page) => {
  await page.goto('/chat');
  const chat = page.getByTestId('chat-page');
  const input = chat.getByPlaceholder(PLACEHOLDER);
  await expect(input).toBeVisible();
  await waitForOpenChatSocket(page);
  return { chat, input };
};

/** Starts a new conversation and waits for its socket, so the next message belongs to it. */
const startNewChat = async (page: Page, chat: Locator) => {
  const opened = await page.evaluate(() => (window as unknown as { __e2eOpenChatSockets: number }).__e2eOpenChatSockets);
  await chat.getByRole('button', { name: 'New Chat' }).click();
  await page.waitForFunction(
    (before) => (window as unknown as { __e2eOpenChatSockets: number }).__e2eOpenChatSockets > before,
    opened
  );
};

/** Fake Web Speech APIs: the test says what the user speaks and reads what Janus says. */
const installFakeSpeech = (page: Page) =>
  page.addInitScript(() => {
    type Handler = ((event?: unknown) => void) | null;
    const state = window as unknown as {
      __speech: { recognitions: FakeRecognition[]; spoken: string[]; say: (text: string) => void };
    };
    class FakeRecognition {
      lang = '';
      continuous = false;
      interimResults = false;
      maxAlternatives = 1;
      onresult: Handler = null;
      onerror: Handler = null;
      onend: Handler = null;
      start() {
        state.__speech.recognitions.push(this);
      }
      stop() {
        this.onend?.();
      }
      abort() {
        this.onend?.();
      }
    }
    state.__speech = {
      recognitions: [],
      spoken: [],
      say(text: string) {
        const recognition = state.__speech.recognitions[state.__speech.recognitions.length - 1];
        const result = Object.assign([{ transcript: text }], { isFinal: true });
        recognition.onresult?.({ resultIndex: 0, results: [result] });
        recognition.onend?.();
      },
    };
    // Both names: browsers that have native recognition expose either.
    for (const name of ['SpeechRecognition', 'webkitSpeechRecognition']) {
      Object.defineProperty(window, name, { configurable: true, writable: true, value: FakeRecognition });
    }
    const speaking: SpeechSynthesisUtterance[] = [];
    Object.defineProperty(window, 'speechSynthesis', {
      configurable: true,
      value: {
        speak(utterance: SpeechSynthesisUtterance) {
          state.__speech.spoken.push(utterance.text);
          speaking.push(utterance);
          // Read instantly: the next utterance's turn.
          setTimeout(() => {
            speaking.splice(speaking.indexOf(utterance), 1);
            utterance.onend?.(new Event('end') as SpeechSynthesisEvent);
          }, 30);
        },
        cancel() {
          speaking.splice(0);
        },
        getVoices: () => [],
      },
    });
  });

test.describe('Chat while Janus works', () => {
  const stub = new LLMStub();
  test.beforeAll(() => stub.start());
  test.afterAll(() => stub.stop());
  // The stub is the shared admin's backend model; it is reset after every test.
  test.use({ asThrowawayUser: false });
  test.beforeEach(async ({ page }) => {
    await trackChatSocketOpen(page);
    await stub.useAsBackendModel(page);
  });
  test.afterEach(async ({ adminRequest }) => {
    await LLMStub.resetBackendModel(adminRequest);
  });

  test('a message typed during a reply queues, can be edited, and is sent when the reply ends', async ({ page }) => {
    const gate = deferred();
    stub.reply(
      replies((request) => {
        const text = lastUserMessage(request);
        if (text.includes('Hold this reply')) return { chunks: ['Working on the first. ', 'First done.'], gate: gate.promise };
        // Echo only the user's own words, not the page context the backend prepends.
        return { chunks: [`Answered: ${text.split('\n').pop()}`] };
      })
    );
    const { chat, input } = await openChat(page);
    await startNewChat(page, chat);

    await input.fill('Hold this reply');
    await input.press('Enter');
    await expect(chat.getByText('Working on the first.')).toBeVisible();
    await expect(input).toBeEnabled();

    await input.fill('Then this one');
    await input.press('Enter');
    const queue = chat.getByRole('list', { name: 'Queued messages' });
    await expect(queue.getByText('Then this one')).toBeVisible();
    await queue.getByRole('button', { name: 'Edit queued message: Then this one' }).click();
    await expect(input).toHaveValue('Then this one');
    await input.fill('Then this one, edited');
    await input.press('Enter');

    gate.release();
    await expect(chat.getByText('Working on the first. First done.')).toBeVisible();
    await expect(chat.getByText('Answered: Then this one, edited')).toBeVisible();
    await expect(queue).toHaveCount(0);
  });

  test('Stop ends the reply, keeps what was said, and the chat goes on', async ({ page }) => {
    const never = deferred();
    stub.reply(
      replies((request) =>
        lastUserMessage(request).includes('Tell me a long story')
          ? { chunks: ['Once upon a time. ', 'This part never arrives.'], gate: never.promise }
          : { chunks: ['A short one instead.'] }
      )
    );
    const { chat, input } = await openChat(page);
    await startNewChat(page, chat);

    await input.fill('Tell me a long story');
    await input.press('Enter');
    await expect(chat.getByText('Once upon a time.')).toBeVisible();
    await chat.getByRole('button', { name: 'Stop reply' }).click();
    await expect(chat.getByText('Stopped.')).toBeVisible();
    await expect(chat.getByRole('button', { name: 'Stop reply' })).toHaveCount(0);

    await input.fill('Shorter please');
    await input.press('Enter');
    await expect(chat.getByText('A short one instead.')).toBeVisible();

    // The stopped reply is stored as it was shown.
    await page.reload();
    await expect(page.getByTestId('chat-page').getByText('Once upon a time.')).toBeVisible();
    await expect(page.getByTestId('chat-page').getByText('Stopped.')).toBeVisible();
    never.release();
  });

  test('"Send now" adds a queued message to the running reply at its next step', async ({ page }) => {
    const gate = deferred();
    const steered = (request: StubRequest) =>
      request.messages.some((message) => message.role === 'user' && message.content.includes('Skip Friday'));
    stub.reply(
      replies((request) => {
        if (steered(request)) return { chunks: ['Noted: Friday stays free.'] };
        if (request.messages.some((message) => message.role === 'tool')) return { chunks: ['(the added message was not read)'] };
        return { chunks: [], toolCalls: [{ name: 'list_memory_facts', arguments: {} }], gate: gate.promise };
      })
    );
    const { chat, input } = await openChat(page);
    await startNewChat(page, chat);

    await input.fill('Plan my week');
    await input.press('Enter');
    await expect(chat.getByRole('button', { name: 'Stop reply' })).toBeVisible();
    await input.fill('Skip Friday');
    await input.press('Enter');
    await chat.getByRole('list', { name: 'Queued messages' }).getByRole('button', { name: /Send now/ }).click();
    await expect(chat.getByText('Adding to the current reply…')).toBeVisible();

    gate.release();
    await expect(chat.getByText('Noted: Friday stays free.')).toBeVisible();
    await expect(chat.getByRole('list', { name: 'Queued messages' })).toHaveCount(0);
    // Shown where it is stored: after the first message, before the reply that read it.
    const transcript = chat.getByRole('region', { name: 'Conversation history' });
    await expect(transcript).toContainText(/Plan my week[\s\S]*Skip Friday[\s\S]*Noted: Friday stays free\./);
  });

  test('talk mode sends speech as a voice message and reads the reply aloud', async ({ page }) => {
    await installFakeSpeech(page);
    stub.reply(
      replies((request) =>
        lastUserMessage(request).includes('What is on today')
          ? { chunks: ['You have **two** meetings. ', 'The first is at nine.'] }
          : { chunks: ['(unexpected request)'] }
      )
    );
    const { chat } = await openChat(page);
    await startNewChat(page, chat);

    await chat.getByRole('button', { name: 'Talk to Janus' }).click();
    const panel = chat.getByRole('region', { name: 'Talk mode' });
    await expect(panel.getByText('Listening…')).toBeVisible();
    await page.evaluate(() => (window as unknown as { __speech: { say: (text: string) => void } }).__speech.say('What is on today?'));

    await expect(chat.getByText('You have two meetings. The first is at nine.')).toBeVisible();
    await expect
      .poll(() => page.evaluate(() => (window as unknown as { __speech: { spoken: string[] } }).__speech.spoken))
      .toEqual(['You have two meetings.', 'The first is at nine.']);
    // The model was asked for a spoken reply; the stored message is what was said.
    const agentRequest = stub.requests.find(
      (request) => request.toolNames.length > 0 && lastUserMessage(request).includes('What is on today')
    );
    expect(lastUserMessage(agentRequest!)).toContain('talking to you by voice');
    await expect(panel.getByText('Listening…')).toBeVisible();

    await panel.getByRole('button', { name: 'End talk mode' }).click();
    await expect(chat.getByPlaceholder(PLACEHOLDER)).toBeVisible();
    // Stored as said: the reload shows the spoken words without the note for the model.
    await page.reload();
    const transcript = page.getByTestId('chat-page').getByRole('region', { name: 'Conversation history' });
    await expect(transcript.getByText('What is on today?', { exact: true })).toBeVisible();
    await expect(transcript).not.toContainText('talking to you by voice');
  });
});
