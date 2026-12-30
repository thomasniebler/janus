import type { Page } from '@playwright/test';
import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { deferred, setPlannerWritesInChat, signInAsNewUser, trackChatSocketOpen, waitForOpenChatSocket } from './helpers';
import { isBriefingRequest, lastUserMessage, LLMStub, type StubReply, type StubRequest } from './llm-stub';

// The main chat and its threads against the real backend: Janus starts threads with its real tool,
// they work without a browser, and the user follows them from the main chat. Only the model's HTTP
// API is the stub.

const stub = new LLMStub();
test.beforeAll(() => stub.start());
test.afterAll(() => stub.stop());
// The stub is the shared backend's model; each test talks as a user of its own.
test.use({ asThrowawayUser: false });
test.afterEach(async ({ adminRequest }) => {
  await LLMStub.resetBackendModel(adminRequest);
});

/** A question as a run's `start_conversation` stores it. */
const ASK = `
from janus.services.conversation_service import ConversationService

ConversationService(db).start_janus_conversation(
    user.id, title="Electricity bill", message="I found no payment for the bill.",
    options=["Paid", "Remind me on Friday"], trigger_id="e2e-main-chat-question"
)
`;

const isThread = (request: StubRequest) => request.messages.some((message) => message.content.includes('<thread_task>'));
const hasRunTool = (request: StubRequest) => request.messages.at(-1)?.role === 'tool';

const script = (main: (request: StubRequest) => StubReply, thread: (request: StubRequest) => StubReply) =>
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    return isThread(request) ? thread(request) : main(request);
  });

const PLAN = { approach: 'I look first and compare then.', steps: ['Look around', 'Compare', 'Suggest one'] };

const startsThreads =
  (...tasks: { title: string; task: string }[]) =>
  (request: StubRequest): StubReply => {
    if (hasRunTool(request)) return { chunks: ['I started them.'] };
    if (!lastUserMessage(request).includes('plan it')) return { chunks: ['Main answer.'] };
    return { chunks: [], toolCalls: tasks.map((task) => ({ name: 'start_thread', arguments: { ...PLAN, ...task } })) };
  };

const openMain = async (page: Page) => {
  await trackChatSocketOpen(page);
  await page.goto('/chat');
  await waitForOpenChatSocket(page);
  return page.getByTestId('chat-page');
};

const say = async (page: Page, text: string) => {
  const input = page.getByRole('region', { name: 'Conversation', exact: true }).getByPlaceholder('Ask a question...');
  await input.fill(text);
  await input.press('Enter');
};

test('Janus starts threads from the main chat and the user follows them there', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page } = await signInAsNewUser(browser, adminPage);
  const gate = deferred();
  script(startsThreads({ title: 'Trip', task: 'Find trains' }, { title: 'Gift', task: 'Find a gift' }), (request) =>
    request.messages.some((message) => message.content.includes('Find trains'))
      ? { chunks: ['Train ', 'at nine.'], gate: gate.promise }
      : { chunks: ['A **paint box**.'] }
  );
  const chat = await openMain(page);
  const transcript = chat.getByRole('region', { name: 'Conversation history' });
  await say(page, 'plan it');
  await expect(transcript.getByText('I started them.')).toBeVisible();
  const trip = transcript.getByTestId('thread-card').filter({ hasText: 'Trip' });
  const gift = transcript.getByTestId('thread-card').filter({ hasText: 'Gift' });
  // What a thread found arrives as a message; its card says only what the thread does.
  const found = (title: string) => transcript.getByRole('group', { name: title });
  await expect(found('Gift')).toContainText('A paint box.');
  await expect(gift).not.toContainText('A paint box.');
  await expect(trip).toContainText('Working…');

  // The main chat is free meanwhile, and it takes nothing from the threads into its own replies.
  await say(page, 'something else');
  await expect(transcript.getByText('Main answer.')).toBeVisible();
  gate.release();
  await expect(found('Trip')).toContainText('Train at nine.');

  // A thread opens beside the main chat, which stays.
  await gift.click();
  const thread = chat.getByRole('region', { name: 'Thread', exact: true });
  await expect(thread.getByRole('heading', { name: 'Gift' })).toBeVisible();
  await expect(thread.getByText('A paint box.')).toBeVisible();
  await thread.getByText('Task from the main chat').click();
  await expect(thread.getByText('Find a gift')).toBeVisible();
  await expect(transcript).toBeVisible();
  await expect(gift).toContainText('Answered');

  // It survives a reload; done moves it out of the way.
  await page.reload();
  await expect(thread.getByText('A paint box.')).toBeVisible();
  await thread.getByRole('button', { name: 'Done' }).click();
  await expect(thread.getByRole('button', { name: 'Reopen' })).toBeVisible();
  await expect(chat.getByRole('button', { name: /^Done 1$/ })).toBeVisible();
  await expect(chat.getByRole('group', { name: 'Threads' }).getByText('Trip')).toBeVisible();
  await thread.getByRole('button', { name: 'Close thread' }).click();
  await expect(thread).toHaveCount(0);
  await context.close();
});

test('the steps of a thread are ticked off on its card while it works', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page } = await signInAsNewUser(browser, adminPage);
  const gate = deferred();
  script(startsThreads({ title: 'Gift', task: 'Find a gift' }), (request) => {
    const updates = request.messages.filter((message) => message.role === 'tool').length;
    if (updates === 0) return { chunks: [], toolCalls: [{ name: 'update_steps', arguments: { done: 1 } }] };
    if (updates === 1) return { chunks: [], toolCalls: [{ name: 'update_steps', arguments: { done: 3 } }], gate: gate.promise };
    return { chunks: ['A paint box.'] };
  });
  const chat = await openMain(page);
  await say(page, 'plan it');
  const card = chat.getByTestId('thread-card');
  await expect(card).toContainText(PLAN.approach);
  const step = (name: string) => card.locator('[data-state]').filter({ hasText: name });
  await expect(step('Look around')).toHaveAttribute('data-state', 'done');
  await expect(step('Compare')).toHaveAttribute('data-state', 'working');
  await expect(step('Suggest one')).toHaveAttribute('data-state', 'open');

  // A click on the list opens the thread beside the chat, with the same list in its head.
  await step('Compare').click();
  const thread = chat.getByRole('region', { name: 'Thread', exact: true });
  await thread.getByText('Step 2 of 3: Compare').click();
  await expect(thread.getByText(PLAN.approach)).toBeVisible();

  gate.release();
  await expect(thread.getByText('A paint box.')).toBeVisible();
  await expect(card).toContainText('All 3 steps done');
  await expect(thread.getByText('All 3 steps done')).toBeVisible();
  await context.close();
});

test('the user answers a question of Janus in the main chat, and the thread goes on by itself', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page, user } = await signInAsNewUser(browser, adminPage);
  const gate = deferred();
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    return lastUserMessage(request).includes('Remind me on Friday')
      ? { chunks: ['I will ', 'remind you on Friday.'], gate: gate.promise }
      : { chunks: ['(unexpected)'] };
  });
  await runBackendPython(ASK, [], { as: user.username });
  const chat = await openMain(page);
  const post = chat.getByRole('region', { name: 'Conversation history' }).getByRole('group', { name: 'Electricity bill' });
  await expect(post).toContainText('I found no payment for the bill.');
  await post.getByRole('button', { name: 'Remind me on Friday' }).click();
  await expect(post.getByRole('button', { name: 'Skip' })).toHaveCount(0);
  await expect(post).toContainText('Working…');

  gate.release();
  await expect(post).toContainText('I will remind you on Friday.');
  await expect(post).not.toContainText('Working…');
  // Nothing opened by itself; the thread has the whole exchange.
  const thread = chat.getByRole('region', { name: 'Thread', exact: true });
  await expect(thread).toHaveCount(0);
  await post.getByRole('button', { name: 'Open thread Electricity bill' }).click();
  await expect(thread.getByText('I found no payment for the bill.')).toBeVisible();
  await expect(thread.getByText('I will remind you on Friday.')).toBeVisible();
  await context.close();
});

test('on a phone the user approves in the thread and goes back to the main chat', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page } = await signInAsNewUser(browser, adminPage);
  await setPlannerWritesInChat(page, 'ask');
  await page.setViewportSize({ width: 390, height: 844 });
  script(startsThreads({ title: 'Gift', task: 'Add a task' }), (request) =>
    hasRunTool(request)
      ? { chunks: ['The task is there.'] }
      : { chunks: [], toolCalls: [{ name: 'create_local_task', arguments: { title: 'Buy a gift' } }] }
  );
  const chat = await openMain(page);
  await say(page, 'plan it');
  const card = chat.getByTestId('thread-card');
  await expect(card).toContainText('Needs your approval');
  await card.click();
  await expect(chat.getByRole('heading', { name: 'Gift' })).toBeVisible();
  await chat.getByRole('button', { name: 'Approve' }).click();
  await expect(chat.getByText('The task is there.')).toBeVisible();

  await chat.getByRole('button', { name: 'Main chat', exact: true }).click();
  await expect(chat.getByTestId('thread-card')).toContainText('Answered');
  await chat.getByRole('button', { name: 'Threads 1' }).click();
  await expect(chat.getByRole('group', { name: 'Threads' }).getByText('Gift')).toBeVisible();
  await expect(chat.getByRole('region', { name: 'Conversation history' })).toHaveCount(0);
  await chat.getByRole('group', { name: 'Threads' }).getByText('Gift').click();
  await expect(chat.getByText('The task is there.')).toBeVisible();
  await context.close();
});

test('the user moves a message into a thread, and continues one that was interrupted', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page } = await signInAsNewUser(browser, adminPage);
  let isDown = false;
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    if (isDown) return { chunks: [], failStatus: 400 };
    return { chunks: [`Answer to: ${lastUserMessage(request).split('\n').at(-1)}`] };
  });
  const chat = await openMain(page);
  await say(page, 'compare the tariffs');
  await expect(chat.getByText('Answer to: compare the tariffs')).toBeVisible();

  isDown = true;
  const question = chat.getByText('compare the tariffs', { exact: true });
  await question.hover();
  await chat.getByRole('button', { name: 'Continue in a thread' }).click();
  const thread = chat.getByRole('region', { name: 'Thread', exact: true });
  await expect(thread.getByText('This thread was interrupted.')).toBeVisible();
  isDown = false;
  await thread.getByRole('button', { name: 'Continue' }).click();
  await expect(thread.getByText('Answer to: compare the tariffs')).toBeVisible();
  await expect(thread.getByText('This thread was interrupted.')).toHaveCount(0);

  // The main chat itself has no delete button.
  await expect(chat.getByRole('button', { name: 'Delete chat Main chat' })).toHaveCount(0);
  await context.close();
});

test('a long main chat shows its newest messages and loads older ones', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page } = await signInAsNewUser(browser, adminPage);
  script(() => ({ chunks: ['Fine.'] }), () => ({ chunks: ['Fine.'] }));
  // Talk over the socket directly: 26 turns are 52 stored messages, two more than are loaded.
  await page.goto('/chat');
  const main = (await (await page.request.get('/api/conversations/main')).json()) as { id: number };
  await page.evaluate(async (id) => {
    const socket = new WebSocket(`${window.location.origin.replace('http', 'ws')}/ws/chat?conversation_id=${id}`);
    await new Promise((resolve) => socket.addEventListener('open', resolve));
    for (let turn = 1; turn <= 26; turn += 1) {
      const ended = new Promise((resolve) => {
        socket.onmessage = (event) => event.data === '__END__' && resolve(null);
      });
      socket.send(`Question number ${turn}.`);
      await ended;
    }
    socket.close();
  }, main.id);
  await page.reload();
  const transcript = page.getByTestId('chat-page').getByRole('region', { name: 'Conversation history' });
  await expect(transcript.getByText('Question number 26.')).toBeVisible();
  await expect(transcript.getByText('Question number 1.')).toHaveCount(0);
  await transcript.getByRole('button', { name: 'Show earlier messages' }).click();
  await expect(transcript.getByText('Question number 1.')).toHaveCount(1);
  await expect(transcript.getByRole('button', { name: 'Show earlier messages' })).toHaveCount(0);
  await context.close();
});
