import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { LLMStub, lastUserMessage } from './llm-stub';

/*
 * Memory & Knowledge -> Year in Review: mail recorded for a topic and a finished task linked
 * to it share one timeline, and the year switch reaches the previous year. Mail only arrives
 * over IMAP, so it is seeded, and the mentions go through the real `TopicService`. The wrapped
 * year runs on a scripted model.
 */

const SEED = `
from datetime import UTC, datetime
from janus.services.topic_service import TopicService

year = datetime.now(UTC).year
account = models.EmailAccount(
    user_id=user.id, name=f"Year review {user.username}", email=f"{user.username}@year-e2e.example",
    imap_server="127.0.0.1", imap_port=1, username="inbox", password="unused", is_active=False,
)
db.add(account)
db.flush()
topic = None
for uid, (when, subject) in enumerate([
    (datetime(year - 1, 6, 10, 12), "First roof quote"),
    (datetime(year - 1, 7, 10, 12), "Second roof quote"),
]):
    email = models.EmailRecord(
        account_id=account.id, message_id=f"<{user.username}-{uid}@year-e2e.example>", imap_uid=uid + 1,
        sender="pm@year-e2e.example", subject=subject, snippet=subject,
        priority=models.Priority.IMPORTANT, received_at=when,
    )
    db.add(email)
    db.flush()
    topic = TopicService(db).record_email_topic(email, user_id=user.id, title="Roof repair", confidence="high")[0]
task = models.PlannerTask(
    user_id=user.id, title="Pay the roofer", status=models.TaskStatus.DONE, completed_at=datetime(year - 1, 8, 5, 12),
)
db.add(task)
db.flush()
db.add(models.PlannerLink(
    user_id=user.id, planner_task_id=task.id, source_type=models.PlannerLinkSource.TOPIC, source_id=topic.id,
))
db.commit()
print(year)
`;

test.describe('Year in Review', () => {
  test.use({ asThrowawayUser: true });

  test('groups last year by topic on one timeline', async ({ page, account }) => {
    const year = Number((await runBackendPython(SEED, [], { as: account.username })).trim());

    await page.goto('/memory');
    await page.getByRole('tab', { name: 'Year in Review' }).click();
    await expect(page).toHaveURL(/tab=review/);
    await expect(page.getByRole('heading', { name: `${year} in review` })).toBeVisible();
    await expect(page.getByText(`Nothing to show for ${year} yet`)).toBeVisible();

    await page.getByRole('button', { name: 'Previous year' }).click();
    await expect(page.getByRole('heading', { name: `${year - 1} in review` })).toBeVisible();
    const timeline = page.getByRole('list', { name: 'Roof repair timeline' });
    for (const title of ['First roof quote', 'Second roof quote', 'Pay the roofer']) {
      await expect(timeline.getByText(title)).toBeVisible();
    }

    await page.getByRole('link', { name: 'Roof repair' }).click();
    await expect(page).toHaveURL(/tab=topics&topic=\d+/);
  });

  // The scripted model picks the seeded topic by the id it finds in the prompt, as a real one would.
  test.describe('wrapped', () => {
    const stub = new LLMStub();
    test.beforeAll(() => stub.start());
    test.afterAll(() => stub.stop());
    test.afterEach(async ({ adminRequest }) => {
      await LLMStub.resetBackendModel(adminRequest);
    });

    test('tells last year as a story written by the chat model', async ({ page, account, adminRequest }) => {
      await stub.useAsBackendModel(adminRequest);
      stub.reply((request) => {
        const topicId = Number(/<topic id="(\d+)" name="Roof repair"/.exec(lastUserMessage(request))?.[1]);
        return {
          chunks: [
            JSON.stringify({
              headline: 'The year of the roof',
              opening: 'It began with a leak.',
              topics: [{ topic_id: topicId, line: 'Two quotes later, it holds.' }],
              closing: 'Stay dry.',
            }),
          ],
        };
      });
      const year = Number((await runBackendPython(SEED, [], { as: account.username })).trim()) - 1;

      await page.goto('/memory?tab=review');
      await page.getByRole('button', { name: 'Previous year' }).click();
      await page.getByRole('button', { name: `Wrap up ${year}` }).click();

      const dialog = page.getByRole('dialog', { name: `${year} wrapped` });
      await expect(dialog.getByText('The year of the roof')).toBeVisible();
      await dialog.getByRole('button', { name: 'Next' }).click();
      await expect(dialog.getByText('emails sorted')).toBeVisible();
      await page.keyboard.press('ArrowRight');
      await expect(dialog.getByText('Your rhythm')).toBeVisible();
      await page.keyboard.press('ArrowRight');
      await expect(dialog.getByText('Two quotes later, it holds.')).toBeVisible();
      await page.keyboard.press('ArrowRight');
      await expect(dialog.getByText('Stay dry.')).toBeVisible();
      await dialog.getByRole('button', { name: 'Done' }).click();
      await expect(dialog).toBeHidden();
      await expect(page.getByRole('button', { name: 'Open story' })).toBeVisible();
    });
  });
});
