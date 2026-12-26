import { type Locator, type Page } from '@playwright/test';
import { expect, test } from './fixtures';
import { deferred, trackChatSocketOpen, waitForOpenChatSocket } from './helpers';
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
});

const openChatPage = async (page: Page) => {
  await page.goto('/chat');
  const chat = page.getByTestId('chat-page');
  await waitForOpenChatSocket(page);
  return chat;
};

const openedSockets = (page: Page) =>
  page.evaluate(() => (window as unknown as { __e2eOpenChatSockets: number }).__e2eOpenChatSockets);

/** Starts a new chat with `text`; the composer must be free, whatever other chats are doing. */
const startChat = async (page: Page, chat: Locator, text: string) => {
  const before = await openedSockets(page);
  await chat.getByRole('button', { name: 'New Chat' }).click();
  await expect.poll(() => openedSockets(page)).toBeGreaterThan(before);
  await expect(chat.getByRole('region', { name: 'Conversation history' })).not.toContainText('marker');
  const input = chat.getByPlaceholder(PLACEHOLDER);
  await input.fill(text);
  await input.press('Enter');
};

test('two chats answer side by side, and the one left behind finishes on its own', async ({ page }) => {
  const gate = deferred();
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    const text = lastUserMessage(request);
    if (text.includes('slow marker')) return { chunks: ['Slow start. ', 'Slow finish.'], gate: gate.promise };
    return { chunks: ['Quick answer.'] };
  });
  const chat = await openChatPage(page);
  const transcript = chat.getByRole('region', { name: 'Conversation history' });

  await startChat(page, chat, 'slow marker please');
  await expect(transcript.getByText('Slow start.')).toBeVisible();

  await startChat(page, chat, 'quick one');
  await expect(transcript.getByText('Quick answer.')).toBeVisible();
  const working = chat.getByTestId('chat-activity');
  // Only the slow one: the quick chat may still show it for a moment after its answer.
  await expect(working).toHaveCount(1);
  await expect(working).toHaveText('Working…');

  gate.release();
  await expect(working).toHaveCount(0);
  const left = chat.locator('[role="button"]').filter({ has: page.getByText('New', { exact: true }) }).first();
  await left.click();
  await expect(transcript.getByText('Slow start. Slow finish.')).toBeVisible();
  await expect(left).toHaveCount(0);
});

test('an approval waits while the user is in another chat, and works after coming back', async ({ page }) => {
  const title = `Parallel approval ${Date.now()}`;
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    if (!lastUserMessage(request).includes('task marker')) return { chunks: ['Something else.'] };
    if (request.messages.some((message) => message.role === 'tool')) return { chunks: ['The task is there.'] };
    return { chunks: [], toolCalls: [{ name: 'create_local_task', arguments: { title } }] };
  });
  const chat = await openChatPage(page);
  const transcript = chat.getByRole('region', { name: 'Conversation history' });
  const card = chat.getByRole('group', { name: /^Janus wants to use/ });

  await startChat(page, chat, 'task marker: add it');
  await expect(card).toBeVisible();

  await startChat(page, chat, 'another chat');
  await expect(transcript.getByText('Something else.')).toBeVisible();
  await expect(card).toHaveCount(0);
  const waiting = chat.getByTestId('chat-activity');
  // The other chat may still show that it works for a moment after its answer.
  await expect(waiting).toHaveCount(1);
  await expect(waiting).toHaveText('Needs your approval');

  await waiting.click();
  await expect(transcript.getByText('task marker: add it')).toHaveCount(1);
  await card.getByRole('button', { name: 'Approve' }).click();
  await expect(transcript.getByText('The task is there.')).toBeVisible();
  await expect(waiting).toHaveCount(0);

  // It survives a reload too, as an ordinary stored reply.
  await page.reload();
  await expect(page.getByTestId('chat-page').getByText('The task is there.')).toBeVisible();
});
