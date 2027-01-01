import { expect, test } from './fixtures';
import { signInAsNewUser, trackChatSocketOpen, waitForOpenChatSocket } from './helpers';
import { isBriefingRequest, lastUserMessage, LLMStub } from './llm-stub';

// A chat tool call that remembered a fact can be taken back from its tool line: the real tool, backend and
// page; only the model's HTTP API is the stub.

const stub = new LLMStub();
test.beforeAll(() => stub.start());
test.afterAll(() => stub.stop());
// The stub is the shared backend's model; the test talks as a user of its own.
test.use({ asThrowawayUser: false });
test.afterEach(async ({ adminRequest }) => {
  await LLMStub.resetBackendModel(adminRequest);
});

test('a fact Janus remembered in chat is forgotten again with Undo on its tool line', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page } = await signInAsNewUser(browser, adminPage);
  const told = 'Remember that I drink oolong.';
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    if (request.messages.at(-1)?.role === 'tool') return { chunks: ['Noted.'] };
    if (!lastUserMessage(request).includes(told)) return { chunks: ['Fine.'] };
    return { chunks: [], toolCalls: [{ name: 'add_memory_fact', arguments: { summary: 'Drinks oolong', detail: told } }] };
  });
  const facts = async () => ((await (await page.request.get('/api/memory/')).json()) as { summary: string }[]).map((fact) => fact.summary);

  await trackChatSocketOpen(page);
  await page.goto('/chat');
  await waitForOpenChatSocket(page);
  const chat = page.getByTestId('chat-page');
  const input = page.getByRole('region', { name: 'Conversation', exact: true }).getByPlaceholder('Ask a question...');
  await input.fill(told);
  await input.press('Enter');
  await expect(chat.getByText('Noted.')).toBeVisible();
  expect(await facts()).toContain('Drinks oolong');

  // The offer is the server's, so it is still there after a reload.
  await page.reload();
  const undo = chat.getByRole('button', { name: 'Undo add_memory_fact' });
  await undo.click();

  await expect(chat.getByTestId('tool-undone')).toBeVisible();
  await expect(undo).toHaveCount(0);
  expect(await facts()).not.toContain('Drinks oolong');

  // Used once: after another reload the tool line has no button.
  await page.reload();
  await expect(chat.getByText('Noted.')).toBeVisible();
  await expect(chat.getByRole('button', { name: 'Undo add_memory_fact' })).toHaveCount(0);
  await context.close();
});
