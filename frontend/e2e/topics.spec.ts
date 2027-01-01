import type { Locator, Page } from '@playwright/test';
import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { answerConfirm, api } from './helpers';

/*
 * Structured topics (JAN-224): a manual topic from Memory -> Topics shows up in
 * the dashboard's Topic Focus widget, and a topic Janus spotted in mail is only *watched*
 * (a candidate, kept off the dashboard) until a second, distinct email corroborates it or
 * the user confirms it. Mail only arrives over IMAP, so the mailbox and its mail are seeded,
 * and each mention goes through the real `TopicService.record_email_topic` that mail
 * processing calls, with its candidate/corroboration rules.
 */

const SEED_MAILBOX = `
from datetime import UTC, datetime, timedelta

stamp = args[0]
account = models.EmailAccount(
    user_id=user.id, name=f"E2E topics mailbox {stamp}", email=f"topics-{stamp}@topics-e2e.example",
    imap_server="127.0.0.1", imap_port=1, username="inbox", password="unused", is_active=False,
)
db.add(account)
db.flush()
for uid in (1, 2):
    db.add(models.EmailRecord(
        account_id=account.id, message_id=f"<{stamp}-{uid}@topics-e2e.example>", imap_uid=uid,
        sender="pm@topics-e2e.example", subject=f"Roof repair quote #{uid}", snippet=f"Roof repair, quote number {uid}",
        priority=models.Priority.IMPORTANT, received_at=datetime.now(UTC) - timedelta(minutes=3 - uid),
    ))
db.commit()
`;

/** Records that mail number \`args[2]\` mentions the topic titled \`args[1]\`, as mail processing would. */
const MENTION = `
from janus.services.topic_service import TopicService

stamp, title, uid = args[0], args[1], int(args[2])
email = db.query(models.EmailRecord).filter(models.EmailRecord.message_id == f"<{stamp}-{uid}@topics-e2e.example>").one()
topics = TopicService(db).record_email_topic(
    email, user_id=user.id, title=title, summary=f"Quotes and scheduling for {title}.", confidence="high",
)
db.commit()
print(" ".join(f"{topic.id}:{topic.status.value}" for topic in topics))
`;

/** Files mail number \`args[1]\` by marker keywords, as mail processing does once it has a priority; prints the topics it went to. */
const FILE_BY_MARKERS = `
from janus.services.topic_service import TopicService

email = db.query(models.EmailRecord).filter(models.EmailRecord.message_id == f"<{args[0]}-{args[1]}@topics-e2e.example>").one()
print(", ".join(topic.title for topic in TopicService(db).file_by_markers(email, user_id=user.id)))
db.commit()
`;

/** One mention, recorded for `username`; returns the topic's id and status after it. */
const mention = async (username: string, stamp: string, title: string, uid: number) => {
  const [id, status] = (await runBackendPython(MENTION, [stamp, title, uid], { as: username })).trim().split(':');
  return { id: Number(id), status };
};

const topicFocus = (page: Page) => page.getByTestId('dashboard-widget-topic_focus');
const focusEntry = (page: Page, title: string): Locator =>
  topicFocus(page).getByRole('button').filter({ hasText: title });

/** The topic's row in the list. */
const topicRow = (page: Page, title: string): Locator =>
  page.locator('li[data-ui-item^="topic:"]').filter({ has: page.getByText(title, { exact: true }) });

/** Opens the list; topics that are not running wait folded under their state. */
const openTopics = async (page: Page, fold?: 'Watching' | 'Finished') => {
  await page.goto('/memory?tab=topics');
  await expect(page.getByRole('textbox', { name: 'Search topics and knowledge' })).toBeVisible();
  if (fold) await page.getByRole('button', { name: new RegExp(`^${fold}`) }).click();
};

const openTopic = async (page: Page, title: string) => {
  await topicRow(page, title).getByRole('button', { name: title }).first().click();
  await expect(page.getByTestId('topic-page').getByRole('heading', { name: title })).toBeVisible();
};

// Every test runs as its own throwaway user (JAN-336): the Topic Focus widget shows a user's
// topics (pinned first, capped), so topics other specs leave on the shared admin, or a widget
// they hide there, must never decide what these tests see.
test.describe('Topics and the Topic Focus widget (JAN-224)', () => {
  test.use({ asThrowawayUser: true });
  let stamp: string;
  let username: string;

  test.beforeEach(async ({ account }) => {
    stamp = `${Date.now()}`;
    username = account.username;
    await runBackendPython(SEED_MAILBOX, [stamp], { as: username });
  });

  test('a manual topic shows on the dashboard; pin, resolve, reactivate and delete follow it there', async ({
    page,
  }) => {
    const title = `Home blog ${stamp}`;
    await openTopics(page);
    await page.getByRole('button', { name: 'New', exact: true }).click();
    await page.getByLabel('Manual topic title').fill(title);
    await page.getByLabel('Manual topic description').fill('Posts and drafts for the home blog.');
    await page.getByLabel('Manual topic marker keywords').fill(`blog-${stamp}, drafts`);
    await page.getByRole('button', { name: /save topic/i }).click();
    // Its page opens. A manual topic is confirmed and active from the start.
    const topicPage = page.getByTestId('topic-page');
    await expect(topicPage.getByRole('heading', { name: title })).toBeVisible();
    await expect(topicPage).toContainText('active');
    await expect(topicPage).not.toContainText('Watching for now');

    await page.goto('/now');
    const entry = focusEntry(page, title);
    await expect(entry).toBeVisible();
    await expect(entry).toContainText('active');
    await expect(entry).toContainText('Posts and drafts for the home blog.');
    await expect(entry).toContainText('0 evidence items');

    // The widget links to the topic's detail.
    await entry.click();
    await expect(page).toHaveURL(new RegExp(`/memory\\?.*topic=\\d+`));
    await expect(page.getByRole('heading', { name: title })).toBeVisible();

    // Pinned topics lead the widget.
    await topicPage.getByRole('button', { name: 'Pin', exact: true }).click();
    await expect(topicPage.getByText('Pinned')).toBeVisible();
    await page.goto('/now');
    await expect(focusEntry(page, title)).toContainText('Pinned');
    await expect(topicFocus(page).locator('[data-ui-item^="topic:"]').first()).toContainText(title);

    // Resolved topics leave the widget and the running topics; reactivating brings them back.
    await openTopics(page);
    await openTopic(page, title);
    await topicPage.getByRole('button', { name: 'Mark resolved' }).click();
    await expect(topicPage.getByRole('button', { name: 'Reactivate' })).toBeVisible();
    await page.goto('/now');
    await expect(topicFocus(page)).toBeVisible();
    await expect(focusEntry(page, title)).toHaveCount(0);

    await openTopics(page);
    await expect(topicRow(page, title)).toHaveCount(0);
    await page.getByRole('button', { name: /^Finished/ }).click();
    await openTopic(page, title);
    await topicPage.getByRole('button', { name: 'Reactivate' }).click();
    await expect(topicPage.getByRole('button', { name: 'Mark resolved' })).toBeVisible();
    await page.goto('/now');
    await expect(focusEntry(page, title)).toBeVisible();

    await openTopics(page);
    await openTopic(page, title);
    await page.getByRole('button', { name: `Delete topic "${title}"` }).click();
    await answerConfirm(page, 'Delete topic?', 'Delete');
    await expect(topicRow(page, title)).toHaveCount(0);
    await page.goto('/now');
    await expect(topicFocus(page)).toBeVisible();
    await expect(focusEntry(page, title)).toHaveCount(0);
  });

  test('the topic page gathers threads, tasks, automations and mail, and each leads back to it', async ({ page }) => {
    const title = `Kitchen renovation ${stamp}`;
    await mention(username, stamp, title, 1);
    const { id } = await mention(username, stamp, title, 2);
    const automation = (await (await api(page, 'post', '/api/runtime/definitions/', {
      name: `Watch the fitter ${stamp}`, objective: 'Look for mail from the fitter.', tool_ids: ['core'], kind: 'manual', timezone: 'UTC',
    })).json()) as { id: number };

    // The automation is put under the topic on its card.
    await page.goto('/automations');
    const card = page.getByTestId(`trigger-definition-${automation.id}`);
    await card.getByRole('button', { name: 'Add to a topic' }).click();
    await card.getByLabel('Topic').selectOption({ label: title });
    await card.getByRole('link', { name: title }).click();

    const contents = page.getByTestId('topic-contents');
    await expect(page.getByRole('heading', { name: title })).toBeVisible();
    await expect(contents.getByRole('list', { name: 'Automations' })).toContainText(`Watch the fitter ${stamp}`);
    await expect(contents.getByRole('list', { name: 'Mentioned in' }).getByRole('listitem')).toHaveCount(2);

    // A task is added and ticked off right there.
    await contents.getByLabel('New task').fill('Choose the worktop');
    await contents.getByRole('button', { name: 'Add' }).click();
    const task = contents.getByRole('checkbox', { name: 'Choose the worktop' });
    await expect(task).not.toBeChecked();
    // The Day page names the topic on the task, and leads back.
    await page.goto('/day');
    await page.getByRole('listitem').filter({ hasText: 'Choose the worktop' }).getByRole('link', { name: title }).click();
    await task.click();
    await expect(task).toBeChecked();

    // A thread about it opens in the chat, names its topic, and is on the page.
    await page.getByRole('button', { name: 'Talk about this' }).click();
    await expect(page).toHaveURL(/\/chat/);
    const bar = page.getByTestId('thread-bar');
    await bar.getByRole('link', { name: title }).click();
    await expect(page).toHaveURL(new RegExp(`topic=${id}`));
    await expect(contents.getByRole('list', { name: 'Threads' }).getByRole('listitem')).toHaveCount(1);

    // Taken out of the topic, the automation is gone from the page.
    await page.goto('/automations');
    await card.getByRole('button', { name: `Change the topic ${title}` }).click();
    await card.getByLabel('Topic').selectOption({ label: 'No topic' });
    await expect(card.getByRole('button', { name: 'Add to a topic' })).toBeVisible();
    await page.goto(`/memory?tab=topics&topic=${id}`);
    await expect(contents.getByRole('list', { name: 'Mentioned in' })).toBeVisible();
    await expect(contents.getByRole('list', { name: 'Automations' })).toHaveCount(0);
  });

  test('a group takes the mail its keywords match, and new topics from it are filed under it', async ({ page }) => {
    const group = `House ${stamp}`;
    await openTopics(page);
    await page.getByRole('button', { name: 'New', exact: true }).click();
    await page.getByRole('radio', { name: 'Group' }).check();
    await page.getByLabel('Group title').fill(group);
    await page.getByLabel('Group marker keywords').fill('plumber');
    await page.getByRole('button', { name: 'Save group' }).click();
    await expect(page.getByTestId('topic-page').getByRole('heading', { name: group })).toBeVisible();

    // "Roof repair" does not match yet; its keywords are changed on the group's page.
    expect((await runBackendPython(FILE_BY_MARKERS, [stamp, 1], { as: username })).trim()).toBe('');
    await openTopics(page);
    await openTopic(page, group);
    await page.getByText('What Janus knows this topic by').click();
    const keywords = page.getByLabel('Edit manual topic marker keywords');
    await expect(keywords).toHaveValue('plumber');
    await keywords.fill('roof, plumber');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('roof', { exact: true })).toBeVisible();
    expect((await runBackendPython(FILE_BY_MARKERS, [stamp, 1], { as: username })).trim()).toBe(group);

    // A topic from that mail is watched under the group, and both pages lead to each other.
    const title = `Roof repair ${stamp}`;
    await mention(username, stamp, title, 1);
    await page.reload();
    const contents = page.getByTestId('topic-contents');
    await expect(contents.getByRole('list', { name: 'Mentioned in' }).getByRole('listitem')).toHaveCount(1);
    await page.getByRole('list', { name: 'Belongs to this topic' }).getByRole('button', { name: title }).first().click();
    await expect(page.getByRole('heading', { name: title })).toBeVisible();
    await page.getByRole('link', { name: group }).click();
    await expect(page.getByRole('heading', { name: group })).toBeVisible();
  });

  test('a group looks through older mail and topics, and takes what is picked', async ({ page }) => {
    const [group, title] = [`House ${stamp}`, `Roof repair ${stamp}`];
    await mention(username, stamp, title, 1);
    await api(page, 'post', '/api/wiki/groups', { title: group, marker_keywords: ['roof'] });
    await openTopics(page);
    await openTopic(page, group);
    const contents = page.getByTestId('topic-contents');
    await expect(contents).toContainText('No mail about this yet.');

    await page.getByRole('button', { name: 'Look for what fits' }).click();
    await expect(page.getByRole('list', { name: 'Topics that fit' })).toContainText('1 of 1 mail fit');
    await page.getByRole('button', { name: 'Add 2 mails and file 1 topic' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Done' })).toContainText('2 mails added, 1 topic filed here');
    await expect(page.getByRole('list', { name: 'Belongs to this topic' })).toContainText(title);
    await expect(contents.getByRole('list', { name: 'Mentioned in' }).getByRole('listitem')).toHaveCount(2);

    await page.getByRole('button', { name: 'Look for what fits' }).click();
    await expect(page.getByText('Nothing else fits this group.')).toBeVisible();
  });

  test('a topic spotted in one email is watched, and a second email promotes it onto the dashboard', async ({
    page,
  }) => {
    const title = `Roof repair ${stamp}`;
    const first = await mention(username, stamp, title, 1);
    expect(first.status).toBe('candidate');

    // A candidate is listed under Watching, explained, and kept off the dashboard.
    await openTopics(page, 'Watching');
    await expect(page.getByText(/keeps these out of briefings and digests/)).toBeVisible();
    await expect(page.getByRole('button', { name: `Confirm ${title}` })).toBeVisible();
    await expect(page.getByRole('list', { name: 'Running topics' })).toHaveCount(0);
    await openTopic(page, title);
    const topicPage = page.getByTestId('topic-page');
    await expect(topicPage).toContainText('Watching for now');
    await topicPage.getByText('What Janus knows this topic by').click();
    await expect(topicPage).toContainText('1 evidence item,');
    await page.goto('/now');
    await expect(topicFocus(page)).toBeVisible();
    await expect(focusEntry(page, title)).toHaveCount(0);

    // The same email again is not corroboration: still one distinct email, still watched.
    expect(await mention(username, stamp, title, 1)).toEqual({ id: first.id, status: 'candidate' });
    await openTopics(page, 'Watching');
    await openTopic(page, title);
    await topicPage.getByText('What Janus knows this topic by').click();
    await expect(topicPage).toContainText('1 evidence item,');

    // A second, distinct email corroborates it: it becomes active everywhere.
    expect(await mention(username, stamp, title, 2)).toEqual({ id: first.id, status: 'active' });
    await openTopics(page);
    await expect(page.getByRole('button', { name: /^Watching/ })).toHaveCount(0);
    await openTopic(page, title);
    await topicPage.getByText('What Janus knows this topic by').click();
    await expect(topicPage).toContainText('2 evidence items,');
    await expect(topicPage).not.toContainText('Watching for now');

    await page.goto('/now');
    const entry = focusEntry(page, title);
    await expect(entry).toContainText('active');
    await expect(entry).toContainText('2 evidence items');
    await expect(entry).toContainText('high');
  });

  test('confirming a watched topic promotes it without more mail', async ({ page }) => {
    const title = `Garden shed permit ${stamp}`;
    expect((await mention(username, stamp, title, 1)).status).toBe('candidate');

    await openTopics(page, 'Watching');
    await page.getByRole('button', { name: `Confirm ${title}` }).click();
    await expect(page.getByRole('list', { name: 'Running topics' })).toContainText(title);

    await page.goto('/now');
    await expect(focusEntry(page, title)).toContainText('active');

    // A confirmed topic keeps its user-chosen status when more mail mentions it.
    await api(page, 'patch', `/api/topics/${(await mention(username, stamp, title, 2)).id}`, { status: 'resolved' });
    expect((await mention(username, stamp, title, 1)).status).toBe('resolved');
    await page.reload();
    await expect(topicFocus(page)).toBeVisible();
    await expect(focusEntry(page, title)).toHaveCount(0);
  });
});
