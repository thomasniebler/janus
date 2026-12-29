import type { Page } from '@playwright/test';
import { lastJsonLine, runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { deferred, setPlannerWritesInChat, signInAsNewUser, trackChatSocketOpen, waitForOpenChatSocket } from './helpers';
import { isBriefingRequest, lastUserMessage, LLMStub, type StubReply, type StubRequest } from './llm-stub';

// Janus passes messages on to threads, closes finished ones and keeps them in step with the user's
// tasks: the real tools, backend and page; only the model's HTTP API is the stub.

const stub = new LLMStub();
test.beforeAll(() => stub.start());
test.afterAll(() => stub.stop());
// The stub is the shared backend's model; each test talks as a user of its own.
test.use({ asThrowawayUser: false });
test.afterEach(async ({ adminRequest }) => {
  await LLMStub.resetBackendModel(adminRequest);
});

/** Two threads with an answer each; the first works on the task "Book Vienna". */
const SEED = `
import json
import janus.planner_service
from janus.services.chat_threads import ChatThreadService
from janus.services.local_planner_service import LocalPlannerService

task = LocalPlannerService(db).create_task(user.id, {"title": "Book Vienna"})
main = ChatThreadService(db).main_chat(user.id)
threads = []
for title, todo in (("Weekend in Vienna", task["id"]), ("Tax papers", None)):
    thread = models.Conversation(
        user_id=user.id, parent_id=main.id, title=title, brief=f"Work on: {title}", planner_task_id=todo
    )
    thread.messages.append(
        models.ConversationMessage(role=models.MessageRole.ASSISTANT, content=f"{title}: I am on it.")
    )
    db.add(thread)
    threads.append(thread)
db.commit()
print(json.dumps([thread.id for thread in threads]))
`;

/** Opens the user's task and thread again. */
const REOPEN = `
db.query(models.PlannerTask).filter_by(user_id=user.id).update({"status": models.TaskStatus.TODO})
db.query(models.Conversation).filter_by(user_id=user.id).update({"done_at": None})
db.commit()
`;

const isThread = (request: StubRequest) => request.messages.some((message) => message.content.includes('<thread_task>'));
const hasRunTool = (request: StubRequest) => request.messages.at(-1)?.role === 'tool';

const script = (main: (request: StubRequest) => StubReply, thread: (request: StubRequest) => StubReply) =>
  stub.reply((request) => {
    if (isBriefingRequest(request)) return { chunks: ['Stub briefing.'] };
    return isThread(request) ? thread(request) : main(request);
  });

/** Passes the given words on, and says so; anything else is answered in the main chat. */
const passesOn =
  (...parts: { thread_id: number; words: string }[]) =>
  (request: StubRequest): StubReply => {
    if (hasRunTool(request)) return { chunks: ['Passed on.'] };
    if (!parts.every(({ words }) => lastUserMessage(request).includes(words))) return { chunks: ['Main answer.'] };
    return { chunks: [], toolCalls: parts.map((part) => ({ name: 'send_to_thread', arguments: part })) };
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

const openTasks = async (page: Page) => {
  await page.getByRole('button', { name: 'Tasks and mail' }).click();
  return page.getByRole('region', { name: 'Tasks and mail' });
};

test('Janus puts the parts of a message into their threads, and the user moves one', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page, user } = await signInAsNewUser(browser, adminPage);
  const [vienna, tax] = lastJsonLine<number[]>(await runBackendPython(SEED, [], { as: user.username }));
  const hotel = 'Take the hotel with breakfast.';
  const receipt = 'The receipt is in my mail.';
  script(passesOn({ thread_id: vienna, words: hotel }, { thread_id: tax, words: receipt }), (request) => ({
    chunks: [`Noted: ${lastUserMessage(request).split('\n').at(-1)}`],
  }));
  const chat = await openMain(page);
  const transcript = chat.getByRole('region', { name: 'Conversation history' });
  await say(page, `${hotel} ${receipt}`);
  const lines = transcript.getByTestId('handover');
  await expect(lines).toHaveCount(2);
  await expect(lines.nth(0)).toContainText('Weekend in Vienna');
  await expect(lines.nth(1)).toContainText('Tax papers');
  // Each thread got its own part only, and answers in the main chat.
  await expect(transcript.getByRole('group', { name: 'Weekend in Vienna' })).toContainText(`Noted: ${hotel}`);
  await expect(transcript.getByRole('group', { name: 'Tax papers' })).toContainText(`Noted: ${receipt}`);

  await lines.nth(1).getByRole('button', { name: 'Move from Tax papers' }).click();
  await lines.nth(1).getByRole('button', { name: 'Weekend in Vienna' }).click();
  await expect(lines.nth(1)).toContainText('Weekend in Vienna');
  await expect(transcript.getByRole('group', { name: 'Weekend in Vienna' })).toContainText(`Noted: ${receipt}`);

  // Back in the main chat, the words are an ordinary message there.
  await lines.nth(1).getByRole('button', { name: 'Move from Weekend in Vienna' }).click();
  await lines.nth(1).getByRole('button', { name: 'Keep in the main chat' }).click();
  await expect(transcript.getByText(receipt, { exact: true })).toBeVisible();
  await expect(transcript.getByText('Main answer.')).toBeVisible();
  await expect(lines).toHaveCount(1);

  // It is still there after a reload.
  await page.reload();
  await lines.first().getByRole('button', { name: 'Open thread Weekend in Vienna' }).click();
  await expect(chat.getByRole('region', { name: 'Thread', exact: true }).getByText(hotel, { exact: true })).toBeVisible();
  await context.close();
});

test('Janus closes a finished thread with its task, and Undo opens both', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page, user } = await signInAsNewUser(browser, adminPage);
  const [vienna] = lastJsonLine<number[]>(await runBackendPython(SEED, [], { as: user.username }));
  const words = 'The hotel is booked.';
  script(passesOn({ thread_id: vienna, words }), (request) =>
    hasRunTool(request)
      ? { chunks: ['Then everything is ready for Vienna.'] }
      : { chunks: [], toolCalls: [{ name: 'finish_thread', arguments: { todo_done: true } }] }
  );
  const chat = await openMain(page);
  const panel = await openTasks(page);
  await expect(panel.getByRole('button', { name: 'Thread', exact: true })).toBeVisible();
  await say(page, words);
  const post = chat.getByRole('region', { name: 'Conversation history' }).getByRole('group', { name: 'Weekend in Vienna' });
  await expect(post).toContainText('Thread done, task ticked off');
  await expect(chat.getByRole('button', { name: /^Done 1$/ })).toBeVisible();
  await expect(panel.getByText('Done with its thread')).toBeVisible();

  await post.getByRole('button', { name: 'Undo: Weekend in Vienna is done' }).click();
  await expect(post).not.toContainText('Thread done');
  await expect(panel.getByRole('checkbox', { name: 'Mark Book Vienna done' })).not.toBeChecked();
  await expect(chat.getByRole('button', { name: /^Done 1$/ })).toHaveCount(0);
  await context.close();
});

test('ticking a task off while its thread works or waits asks what becomes of the thread', async ({ page: adminPage, browser }) => {
  await stub.useAsBackendModel(adminPage);
  const { context, page, user } = await signInAsNewUser(browser, adminPage);
  await setPlannerWritesInChat(page, 'ask');
  const [vienna] = lastJsonLine<number[]>(await runBackendPython(SEED, [], { as: user.username }));
  const words = 'Remember the train too.';
  const gate = deferred();
  let wantsApproval = true;
  script(passesOn({ thread_id: vienna, words }), (request) => {
    if (hasRunTool(request)) return { chunks: ['Fine.'] };
    return wantsApproval
      ? { chunks: [], toolCalls: [{ name: 'create_local_task', arguments: { title: 'Book the train' } }] }
      : { chunks: ['The train ', 'is at nine.'], gate: gate.promise };
  });
  const chat = await openMain(page);
  const panel = await openTasks(page);
  await say(page, words);
  await expect(panel.getByRole('button', { name: 'Thread needs your approval' })).toBeVisible();
  const box = panel.getByRole('checkbox', { name: 'Mark Book Vienna done' });
  await box.click();
  await expect(panel.getByText('The thread still waits for your approval.')).toBeVisible();
  await expect(box).toBeChecked();
  await panel.getByRole('button', { name: 'Close both' }).click();
  await expect(box).toHaveCount(0);
  await expect(chat.getByRole('button', { name: /^Done 1$/ })).toBeVisible();
  await expect(panel.getByText('Book the train')).toHaveCount(0); // the approval is refused

  // The other answer, on a phone: the thread works on and closes by itself.
  wantsApproval = false;
  await page.setViewportSize({ width: 390, height: 844 });
  await runBackendPython(REOPEN, [], { as: user.username });
  await page.reload();
  await say(page, words);
  await expect(chat.getByRole('region', { name: 'Conversation history' }).getByText('Passed on.')).toHaveCount(2);
  const sheet = await openTasksOnPhone(page);
  await expect(sheet.getByRole('button', { name: 'Thread is working' })).toBeVisible();
  await sheet.getByRole('checkbox', { name: 'Mark Book Vienna done' }).click();
  await sheet.getByRole('button', { name: 'Keep running' }).click();
  await expect(sheet.getByRole('checkbox', { name: 'Mark Book Vienna done' })).toHaveCount(0);
  await sheet.getByRole('button', { name: 'Close tasks and mail' }).click();
  gate.release();
  const post = chat.getByRole('group', { name: 'Weekend in Vienna' });
  await expect(post).toContainText('The train is at nine.');
  await expect(post).toContainText('Thread done, task ticked off');
  await context.close();
});

/** On a phone the panel is one line above the message field. */
const openTasksOnPhone = async (page: Page) => {
  await page.getByRole('button', { name: /^(\d+ tasks?|Tasks and mail)/ }).click();
  return page.getByRole('region', { name: 'Tasks and mail' });
};
