import { type Locator, type Page } from '@playwright/test';
import { expect, test } from './fixtures';
import { deferred, setPlannerWritesInChat, trackChatSocketOpen, waitForOpenChatSocket } from './helpers';
import { isBriefingRequest, lastUserMessage, LLMStub } from './llm-stub';

// Every chat is its own session: one never waits for another, and leaving a chat neither
// stops its reply nor loses its approval card. Against the real backend; only the model's
// HTTP API is the stub.

const PLACEHOLDER = 'Ask a question...';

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
  await setPlannerWritesInChat(adminRequest, null);
});

const openChatPage = async (page: Page) => {
  await page.goto('/chat');
  const chat = page.getByTestId('chat-page');
  await waitForOpenChatSocket(page);
  return chat;
};

/** Starts a thread with `text` beside the main chat; its composer is free, whatever other chats are doing. */
const startThread = async (chat: Locator, text: string) => {
  await chat.getByRole('button', { name: 'New thread', exact: true }).click();
  const thread = chat.getByRole('region', { name: 'Thread', exact: true });
  await expect(thread.getByText('A thread for one subject.')).toBeVisible();
  const input = thread.getByPlaceholder(PLACEHOLDER);
  await input.fill(text);
  await input.press('Enter');
};

test('two threads answer side by side, and the one left behind finishes on its own', async ({ page }) => {
  const gate = deferred();
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    const text = lastUserMessage(request);
    if (text.includes('slow marker')) return { chunks: ['Slow start. ', 'Slow finish.'], gate: gate.promise };
    return { chunks: ['Quick answer.'] };
  });
  const chat = await openChatPage(page);
  const transcript = chat.getByRole('region', { name: 'Thread messages' });

  await startThread(chat, 'slow marker please');
  await expect(transcript.getByText('Slow start.')).toBeVisible();

  await startThread(chat, 'quick one');
  await expect(transcript.getByText('Quick answer.')).toBeVisible();
  const working = chat.getByTestId('chat-activity');
  // Only the slow one: the quick thread may still show it for a moment after its answer.
  await expect(working).toHaveCount(1);
  await expect(working).toHaveText('Working…');

  gate.release();
  await expect(working).toHaveCount(0);
  // What it says arrives in the main chat, which leads to it.
  const report = chat
    .getByRole('region', { name: 'Conversation history' })
    .getByRole('group')
    .filter({ hasText: 'Slow start. Slow finish.' })
    .last();
  await report.getByRole('button', { name: /^Open thread/ }).click();
  await expect(transcript.getByText('Slow start. Slow finish.')).toBeVisible();
});

test('an approval waits while the user is in another thread, and works after coming back', async ({ page }) => {
  const title = `Parallel approval ${Date.now()}`;
  await setPlannerWritesInChat(page, 'ask');
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    if (!lastUserMessage(request).includes('task marker')) return { chunks: ['Something else.'] };
    if (request.messages.some((message) => message.role === 'tool')) return { chunks: ['The task is there.'] };
    return { chunks: [], toolCalls: [{ name: 'create_local_task', arguments: { title } }] };
  });
  const chat = await openChatPage(page);
  const transcript = chat.getByRole('region', { name: 'Thread messages' });
  const card = chat.getByRole('group', { name: /^Janus wants to use/ });

  await startThread(chat, 'task marker: add it');
  await expect(card).toBeVisible();

  await startThread(chat, 'another chat');
  await expect(transcript.getByText('Something else.')).toBeVisible();
  await expect(card).toHaveCount(0);
  const waiting = chat.getByTestId('chat-activity').filter({ hasText: 'Needs your approval' });
  await expect(waiting).toBeVisible();

  await waiting.click();
  await expect(transcript.getByText('task marker: add it')).toHaveCount(1);
  await card.getByRole('button', { name: 'Approve' }).click();
  await expect(transcript.getByText('The task is there.')).toBeVisible();
  await expect(waiting).toHaveCount(0);

  // It survives a reload too, as an ordinary stored reply.
  await page.reload();
  await expect(transcript.getByText('The task is there.')).toBeVisible();
});
