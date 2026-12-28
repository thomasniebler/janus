import type { Page } from '@playwright/test';
import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { api, resumeStubbedChat } from './helpers';

/*
 * Mail and tasks in the chat: a mail as a card with a draft, and the panel beside the chat. There is no
 * model in the e2e run, so a card is stored through the services `render_ui` uses, and the turn that
 * changes tasks is stubbed on the socket while the change itself goes through the API.
 */

/** Two mails that wait for an answer, the first also as a card with a draft in the main chat. Nothing listens on the SMTP port. */
const SEED_MAIL = `
from datetime import timedelta
from janus import planner_service  # before the mail services, which import each other through it
from janus.services import mail_cards, ui_blocks
from janus.services.chat_threads import ChatThreadService
from janus.time_utils import utcnow

account = models.EmailAccount(name="E2E mail " + user.username, email=user.username + "@example.org", password="x",
                              imap_server="imap.127.0.0.1.invalid", user_id=user.id, is_active=True)
db.add(account)
db.commit()
mails = [
    models.EmailRecord(account_id=account.id, message_id=f"<e2e-{number}-{user.id}@example.org>", subject=subject, sender=sender,
                       snippet=snippet, priority=models.Priority.IMPORTANT, needs_reply=True,
                       received_at=utcnow() - timedelta(hours=number))
    for number, (subject, sender, snippet) in enumerate([
        ("E2E appointment", "Dr. White <desk@white.example>", "Could you come at 11:30?"),
        ("E2E slides", "Jonas <jonas@example.org>", "I need them on Monday."),
    ], 1)
]
db.add_all(mails)
db.commit()
block = ui_blocks.validate_block({"type": "mail", "email_id": mails[0].id, "note": "They ask for 11:30.", "draft": "11:30 is fine."})
chat = ChatThreadService(db).main_chat(user.id)
message = models.ConversationMessage(conversation_id=chat.id, role=models.MessageRole.ASSISTANT, content="One mail needs you.")
message.ui_blocks.append(ui_blocks.to_row(mail_cards.fill(db, user.id, block), 0))
db.add(message)
db.commit()
`;

const username = async (page: Page) => ((await (await api(page, 'get', '/api/auth/me')).json()) as { username: string }).username;

const panelOf = (page: Page) => page.getByRole('region', { name: 'Tasks and mail' });

/** Answers a message about moving with a task tool call, while `change` happens on the server. */
const stubTaskTurn = (page: Page, change: () => Promise<unknown>) =>
  page.routeWebSocket(/\/ws\/chat/, (ws) => {
    resumeStubbedChat(ws);
    ws.onMessage(async (raw) => {
      if (!raw.toString().includes('Move')) return;
      const event = (phase: string) =>
        '__TOOL_EVENT__:' +
        JSON.stringify({
          call_id: 'run-1', tool_id: 'planner.local.write', tool_name: 'update_local_task', phase, args: {}, args_truncated: false,
          result_preview: phase === 'end' ? 'ok' : null, result_truncated: false, duration_ms: phase === 'end' ? 3 : null,
        });
      ws.send('__START__');
      ws.send(event('start'));
      await change();
      for (const frame of [event('end'), 'Moved.', '__END__']) ws.send(frame);
    });
  });

const inDays = (days: number): string => {
  const day = new Date();
  day.setUTCDate(day.getUTCDate() + days);
  day.setUTCHours(12, 0, 0, 0);
  return day.toISOString();
};

const addTask = async (page: Page, title: string, dueAt: string): Promise<number> =>
  ((await (await api(page, 'post', '/api/planner/local/tasks', { title, due_at: dueAt })).json()) as { id: number }).id;

const send = async (page: Page, text: string) => {
  const input = page.getByPlaceholder('Ask a question...');
  await input.fill(text);
  await input.press('Enter');
};

test.describe('Mail and tasks in the chat', () => {
  test.use({ asThrowawayUser: true, timezoneId: 'UTC', viewport: { width: 1360, height: 860 } });

  test('a mail card keeps its draft when it cannot be sent, and Skip settles it everywhere', async ({ page }) => {
    await runBackendPython(SEED_MAIL, [], { as: await username(page) });
    await page.goto('/chat');

    const card = page.getByRole('region', { name: 'Mail: E2E appointment' });
    await expect(card.getByText('My draft, to desk@white.example')).toBeVisible();
    await card.getByRole('button', { name: 'Edit' }).click();
    await card.getByRole('textbox', { name: 'Your reply' }).fill('11:30 works for me.');
    await card.getByRole('button', { name: 'Send reply' }).click();
    // No mail server answers: the user hears of it and the text is still there.
    await expect(card.getByRole('alert')).toBeVisible();
    await expect(card.getByRole('textbox', { name: 'Your reply' })).toHaveValue('11:30 works for me.');

    await page.getByRole('button', { name: 'Tasks and mail' }).click();
    const panel = panelOf(page);
    await panel.getByRole('tab', { name: 'Mail 2' }).click();
    await card.getByRole('button', { name: 'Skip' }).click();
    await expect(card.getByText('Skipped')).toBeVisible();
    await expect(panel.getByRole('tab', { name: 'Mail 1' })).toBeVisible();
    await panel.getByRole('button', { name: 'Skip E2E slides' }).click();
    // It still matters, but nobody waits for an answer.
    await expect(panel.getByRole('region', { name: 'Needs your answer' })).toHaveCount(0);
    await expect(panel.getByRole('region', { name: 'Good to know' }).getByText('E2E slides')).toBeVisible();

    await page.reload();
    await expect(card.getByText('Skipped')).toBeVisible();
    await expect(panelOf(page).getByRole('tab', { name: 'Mail' })).toHaveAttribute('aria-selected', 'true');
  });

  for (const shell of ['v2', 'v4']) {
    test(`tasks open beside the chat when Janus changes one, and Undo puts it back (${shell})`, async ({ page }) => {
      const id = await addTask(page, 'E2E tax papers', inDays(1));
      await stubTaskTurn(page, () => api(page, 'patch', `/api/planner/local/tasks/${id}`, { due_at: inDays(3) }));
      await page.goto(`/chat?ui=${shell}`);
      const panel = panelOf(page);
      await page.getByRole('button', { name: 'Tasks and mail' }).click();
      await expect(panel.getByRole('region', { name: 'Tomorrow' }).getByText('E2E tax papers')).toBeVisible();
      await panel.getByRole('button', { name: 'Close tasks and mail' }).click();
      await expect(panel).toHaveCount(0);
      await send(page, 'Move the tax papers');
      await expect(panel.getByText('Moved from tomorrow')).toBeVisible();
      await expect(panel.getByRole('region', { name: 'This week' }).getByText('E2E tax papers')).toBeVisible();
      await panel.getByRole('button', { name: 'Undo: E2E tax papers' }).click();
      await expect(panel.getByRole('region', { name: 'Tomorrow' }).getByText('E2E tax papers')).toBeVisible();
      await expect(panel.getByText('Moved from tomorrow')).toHaveCount(0);

      await panel.getByRole('textbox', { name: 'Add a task' }).fill('E2E buy milk');
      await panel.getByRole('button', { name: 'Add', exact: true }).click();
      await panel.getByRole('checkbox', { name: 'Mark E2E buy milk done' }).click();
      await expect(panel.getByText('E2E buy milk')).toHaveCount(0);
      await panel.getByRole('button', { name: 'Close tasks and mail' }).click();
      await expect(panel).toHaveCount(0);
    });
  }

  test('on a phone the panel is one line above the composer', async ({ page }) => {
    const id = await addTask(page, 'E2E tax papers', inDays(1));
    await page.setViewportSize({ width: 390, height: 844 });
    await stubTaskTurn(page, () => api(page, 'patch', `/api/planner/local/tasks/${id}`, { due_at: inDays(3) }));
    await page.goto('/chat');
    await expect(page.getByRole('button', { name: '1 task', exact: true })).toBeVisible();
    await send(page, 'Move the tax papers');
    await page.getByRole('button', { name: '1 task, 1 just changed' }).click();
    const panel = panelOf(page);
    await expect(panel.getByText('Moved from tomorrow')).toBeInViewport();
    await panel.getByRole('button', { name: 'Close tasks and mail' }).click();
    await expect(page.getByText('Moved.')).toBeVisible();
  });
});
