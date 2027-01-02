import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { api } from './helpers';

/**
 * Plan my day and promises from sent mail both arrive as suggestions on the Day page. The sent mail is recorded
 * as the Sent-folder reader would record it.
 */
const SENT_PROMISE = `
from janus import planner_service  # before the mail modules: an import cycle of the planner
from janus.mail import sent
from janus.time_utils import utcnow

account = models.EmailAccount(name=args[0], email="me@example.org", password="x", user_id=user.id)
db.add(account)
db.commit()
sent.record(db, account, sent.SentItem(
    message_id="<" + args[0] + "@me>", sent_at=utcnow(), subject="Figures",
    body="Hi Anna,\\n" + args[1] + "\\n\\n> Can you send them?", recipients=("anna@example.org",),
))
print(db.query(models.PlannerSuggestion).filter_by(user_id=user.id).count())
`;

test.describe('Plan my day', () => {
  test.use({ asThrowawayUser: true });

  test('offers a time block for a task due today, or says that the day has no room left', async ({ page }) => {
    const title = `Tax papers ${Date.now()}`;
    const noon = new Date();
    noon.setUTCHours(12, 0, 0, 0);
    await api(page, 'post', '/api/planner/local/tasks', { title, due_at: noon.toISOString() });

    await page.goto('/day');
    await page.getByRole('button', { name: 'Plan my day' }).click();
    const said = page.getByRole('status').filter({ hasText: /time block|no free time/ });
    await expect(said).toBeVisible();

    // The browser and the server run in UTC; after 17:15 no block fits before 18:00 any more.
    if ((await said.textContent())?.includes('no free time')) return;
    const block = page.getByRole('group', { name: `Suggestion: Time for: ${title}` });
    await expect(block).toContainText('Plan my day');
    await block.getByRole('button', { name: `Add: Time for: ${title}` }).click();
    await expect(block).toHaveCount(0);
    await expect(page.getByText(`Time for: ${title}`).first()).toBeVisible();

    // Asked again, nothing is offered twice.
    await page.getByRole('button', { name: 'Plan my day' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Everything due today is planned or was skipped.' })).toBeVisible();
  });

  test('a promise in a sent mail is offered as a task', async ({ page, account }) => {
    const promise = `I'll send you the figures ${Date.now()} tomorrow.`;
    expect((await runBackendPython(SENT_PROMISE, [`mailbox-${Date.now()}`, promise], { as: account.username })).trim()).toBe('1');

    await page.goto('/day');
    const suggestion = page.getByRole('group', { name: `Suggestion: ${promise}` });
    await expect(suggestion).toContainText('You promised this to anna@example.org');
    await suggestion.getByRole('button', { name: `Add: ${promise}` }).click();
    await expect(suggestion).toHaveCount(0);
    await expect(page.getByText(promise).first()).toBeVisible();
  });
});
