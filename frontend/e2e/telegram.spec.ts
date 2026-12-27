import type { Page } from '@playwright/test';
import { startFakeUpstream, type FakeUpstream, type RecordedRequest } from './fake-upstream';
import { E2E_FAKE_UPSTREAM_PORT } from './env';
import { expect, test } from './fixtures';
import { api, setPlannerWritesInChat } from './helpers';
import { lastUserMessage, LLMStub } from './llm-stub';

// JAN-405: the Telegram connector against a fake Bot API on the fixed fake-upstream port
// (JANUS_TELEGRAM_API_BASE_URL points there). The user connects a bot in Settings ->
// Connections, sends /start <code> from their chat (queued in the fake), sees it linked, and
// sends a test message, which reaches only the linked chat. Runs as a throwaway user.

test.use({ asThrowawayUser: true });

const TOKEN = '424242:E2E_fake-telegram-token';
const CHAT_ID = 777001;
/** Every message goes to the linked chat, and Telegram fetches no address in it. */
const TO_OWNER = { chat_id: String(CHAT_ID), link_preview_options: { is_disabled: true } };

interface SentMessage {
  chat_id: string;
  text: string;
  reply_markup?: { inline_keyboard: { text: string; callback_data: string }[][] };
}

let upstream: FakeUpstream;
let queued: Record<string, unknown>[] = [];

const handler = (request: RecordedRequest) => {
  const match = /^\/telegram\/bot([^/]+)\/(\w+)$/.exec(request.url);
  if (!match) return undefined;
  const [, token, method] = match;
  if (token !== TOKEN) return { status: 401, json: { ok: false, description: 'Unauthorized' } };
  if (method === 'getMe') return { json: { ok: true, result: { id: 1, is_bot: true, username: 'janus_e2e_bot' } } };
  if (method === 'getUpdates') {
    const offset = Number((JSON.parse(request.body || '{}') as { offset?: number }).offset ?? 0);
    return { json: { ok: true, result: queued.filter((update) => Number(update.update_id) >= offset) } };
  }
  if (['sendChatAction', 'answerCallbackQuery', 'editMessageReplyMarkup'].includes(method)) return { json: { ok: true, result: true } };
  if (method === 'sendMessage') return { json: { ok: true, result: { message_id: 5 } } };
  return { status: 404, json: { ok: false } };
};

const sentMessages = () =>
  upstream.requests
    .filter((request) => request.url.endsWith('/sendMessage'))
    .map((request) => JSON.parse(request.body) as SentMessage);

test.beforeAll(async () => {
  upstream = await startFakeUpstream(E2E_FAKE_UPSTREAM_PORT, handler);
});
test.afterAll(async () => {
  await upstream.close();
});

/** The owner writes in the linked chat. */
const write = (text: string) => {
  const id = queued.length + 1;
  queued.push({ update_id: id, message: { message_id: id, date: 1764100000 + id, chat: { id: CHAT_ID, type: 'private' }, text } });
};

/** The owner presses a button of the newest message that has some. */
const press = (label: string) => {
  const asked = sentMessages().filter((message) => message.reply_markup).at(-1);
  const button = asked?.reply_markup?.inline_keyboard[0].find((candidate) => candidate.text === label);
  expect(button).toBeDefined();
  queued.push({
    update_id: queued.length + 1,
    callback_query: { id: 'cb', data: button?.callback_data, message: { message_id: 5, chat: { id: CHAT_ID } } },
  });
};

/** Connects the bot in Settings and links the chat; returns the card. */
const linkBot = async (page: Page) => {
  queued = [];
  upstream.requests.length = 0;
  await page.goto('/settings?tab=connections&sub=messaging');
  const card = page.getByTestId('telegram-config');
  await card.getByLabel('Bot token').fill(TOKEN);
  await card.getByRole('button', { name: 'Connect' }).click();
  const code = /\/start (\d{8})/.exec((await card.getByTestId('telegram-pairing').textContent()) ?? '')?.[1];
  write(`/start ${code}`);
  await expect(card).toContainText('linked to your chat', { timeout: 30_000 });
  return card;
};

test('connect a bot, link your chat with the pairing code, and send a test message', async ({ page }) => {
  queued = [];
  await page.goto('/settings?tab=connections&sub=messaging');
  const card = page.getByTestId('telegram-config');
  await card.getByLabel('Bot token').fill('999:WRONG');
  await card.getByRole('button', { name: 'Connect' }).click();
  await expect(card).toContainText('Telegram rejected the bot token');

  await card.getByLabel('Bot token').fill(TOKEN);
  await card.getByRole('button', { name: 'Connect' }).click();
  const pairing = card.getByTestId('telegram-pairing');
  await expect(pairing).toContainText('/start ');
  const code = /\/start (\d{8})/.exec((await pairing.textContent()) ?? '')?.[1];
  expect(code).toMatch(/^\d{8}$/);
  expect(await (await page.request.get('/api/telegram')).text()).not.toContain(TOKEN);

  // A stranger's message is ignored; the owner's /start links the chat.
  queued = [
    { update_id: 1, message: { message_id: 1, date: 1764100000, chat: { id: 1234, type: 'private' }, text: '/start 00000000' } },
    { update_id: 2, message: { message_id: 2, date: 1764100001, chat: { id: CHAT_ID, type: 'private' }, text: `/start ${code}` } },
  ];
  await expect(card).toContainText('linked to your chat', { timeout: 30_000 });
  expect(sentMessages()).toEqual([{ ...TO_OWNER, text: 'Linked to Janus. Messages you send here can start your Telegram triggers.' }]);

  await card.getByRole('button', { name: 'Send test message' }).click();
  await expect(card).toContainText('Test message sent.');
  expect(sentMessages().at(-1)).toEqual({ ...TO_OWNER, text: 'Test message from Janus.' });

  await card.getByRole('button', { name: 'Disconnect' }).click();
  await expect(card.getByLabel('Bot token')).toBeVisible();
  await api(page, 'get', '/api/telegram');
});

test.describe('chatting over Telegram', () => {
  const stub = new LLMStub();
  test.beforeAll(() => stub.start());
  test.afterAll(() => stub.stop());
  test.beforeEach(({ adminRequest }) => stub.useAsBackendModel(adminRequest));
  test.afterEach(({ adminRequest }) => LLMStub.resetBackendModel(adminRequest));

  test('answers in an ordinary chat, asks before it changes something, and shows it all in the app', async ({ page }) => {
    stub.reply((request) => {
      const last = request.messages.at(-1);
      if (last?.role === 'tool') return { chunks: [last.content.includes('BLOCKED') ? 'I did not save it.' : 'Saved.'] };
      if (lastUserMessage(request).includes('Remember the milk')) {
        return { chunks: [], toolCalls: [{ name: 'create_local_task', arguments: { title: 'E2E milk' } }] };
      }
      return { chunks: ['Nice to ', 'hear from you.'] };
    });
    const card = await linkBot(page);
    await setPlannerWritesInChat(page, 'ask');
    const chat = card.getByRole('checkbox', { name: 'Chat with Janus in Telegram' });
    await expect(chat).not.toBeChecked();
    await chat.click();
    await expect(chat).toBeChecked();

    const lastSent = () => sentMessages().at(-1)?.text;
    write('Good morning');
    await expect.poll(lastSent, { timeout: 30_000 }).toBe('Nice to hear from you.');
    write('Remember the milk');
    await expect.poll(lastSent, { timeout: 30_000 }).toContain('E2E milk');
    expect(lastSent()).toContain('May I do this?');
    press('Deny');
    await expect.poll(lastSent, { timeout: 30_000 }).toBe('I did not save it.');

    await page.goto('/chat');
    const chatPage = page.getByTestId('chat-page');
    // The model stub names every chat the same; this one is the newest.
    await chatPage.getByRole('button').filter({ hasText: 'E2E stub conversation' }).first().click();
    const transcript = chatPage.getByRole('region', { name: 'Conversation history' });
    await expect(transcript).toContainText(/Good morning[\s\S]*Nice to hear from you\.[\s\S]*Remember the milk[\s\S]*I did not save it\./);
    await expect(transcript).not.toContainText('writes from Telegram');
  });
});
