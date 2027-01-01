import type { Page } from '@playwright/test';
import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { api } from './helpers';

/*
 * Mail conversations: the mail page folds a conversation behind its newest mail, and Day says who waits for whom.
 * The Sent folder is not read in the e2e run (no mailbox), so sent mail is recorded through the service the
 * monitors use.
 */

/** A conversation of three mails, one other mail, and two sent questions of which one was answered. */
const SEED = `
from datetime import timedelta
from janus.mail import sent
from janus.time_utils import utcnow

account = models.EmailAccount(name="E2E threads " + user.username, email=user.username + "@example.org", password="x",
                              imap_server="imap.127.0.0.1.invalid", user_id=user.id, is_active=True)
db.add(account)
db.commit()
def mail(number, subject, conversation, **fields):
    return models.EmailRecord(account_id=account.id, message_id=f"<e2e-thread-{number}-{user.id}@example.org>", subject=subject,
                              sender="Ann <ann@example.org>", snippet="Text", priority=models.Priority.IMPORTANT,
                              received_at=utcnow() - timedelta(hours=number), conversation_key=conversation, **fields)
db.add_all([
    mail(1, "Re: E2E lunch, Tuesday?", f"lunch-{user.id}", needs_reply=True),
    mail(2, "E2E bill", None),
    mail(3, "Re: E2E lunch", f"lunch-{user.id}"),
    mail(4, "E2E lunch", f"lunch-{user.id}"),
    mail(5, "Re: E2E offer", f"<e2e-offer-{user.id}@example.org>".strip("<>")),
])
db.commit()
for name, subject in (("roof", "E2E quote for the roof"), ("offer", "E2E offer")):
    sent.record(db, account, sent.SentItem(message_id=f"<e2e-{name}-{user.id}@example.org>", sent_at=utcnow() - timedelta(days=3),
                                           subject=subject, body="Could you send it this week?", recipients=("roofer@example.org",)))
`;

const username = async (page: Page) => ((await (await api(page, 'get', '/api/auth/me')).json()) as { username: string }).username;

test.describe('Mail conversations', () => {
  test.use({ asThrowawayUser: true, timezoneId: 'UTC', viewport: { width: 1360, height: 860 } });

  test('the mail page folds a conversation behind its newest mail', async ({ page }) => {
    await runBackendPython(SEED, [], { as: await username(page) });
    await page.goto('/emails');

    await expect(page.getByRole('heading', { name: 'Re: E2E lunch, Tuesday?' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'E2E bill' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'E2E lunch', exact: true })).toBeHidden();

    await page.getByRole('button', { name: 'Show 2 more in this conversation' }).click();

    await expect(page.getByRole('heading', { name: 'E2E lunch', exact: true })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Re: E2E lunch', exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /more in this conversation/ })).toHaveCount(1);
  });

  test('Day says who waits for whom, and both lines can be taken off', async ({ page }) => {
    await runBackendPython(SEED, [], { as: await username(page) });
    await page.goto('/day');

    const card = page.getByRole('region', { name: 'Waiting for an answer' });
    const owed = card.getByRole('list', { name: 'You owe an answer' });
    const unanswered = card.getByRole('list', { name: 'No answer yet' });
    await expect(owed.getByRole('link', { name: /Re: E2E lunch, Tuesday\?/ })).toBeVisible();
    await expect(unanswered.getByRole('listitem')).toHaveCount(1);
    await expect(unanswered.getByRole('listitem')).toContainText('E2E quote for the roof');
    await expect(unanswered.getByRole('listitem')).toContainText('To roofer@example.org · 3 days ago');

    await card.getByRole('button', { name: 'Stop waiting for E2E quote for the roof' }).click();
    await expect(unanswered).toBeHidden();
    await card.getByRole('button', { name: 'Skip Re: E2E lunch, Tuesday?' }).click();
    await expect(card).toBeHidden();

    await page.reload();
    await expect(page.getByRole('region', { name: 'Mail that matters' })).toBeVisible();
    await expect(card).toBeHidden();
  });
});
