import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

/**
 * What the memory review did not decide by itself waits for the user: an entry that may be a standing rule or a
 * wish about one piece of work, and a merge of two facts. Both are seeded as the review would leave them.
 */
const PROPOSALS = `
from janus.services import memory_proposals
from janus.services.memory_service import MemoryService

rows = [
    MemoryService(db).create_fact(user_id=user.id, summary=text, source=models.AgentMemorySource.AGENT)
    for text in (args[1], args[2])
]
memory_proposals.suggest_fact(db, user_id=user.id, summary=args[0], detail=None, quote="Keep it short", conversation_id=None)
merged = models.AgentMemoryFact(user_id=user.id, summary=args[3], source=models.AgentMemorySource.COMPACTION)
print(memory_proposals.propose_merge(db, user.id, rows, merged))
db.commit()
`;

test.describe('Memory proposals', () => {
  test.use({ asThrowawayUser: true });

  test('an unsure entry and a merge wait for the user, who answers both on the Memory page', async ({ page, account }) => {
    const stamp = Date.now();
    const [unsure, first, second, merged] = [`Wants short answers ${stamp}`, `Mia swims on Tuesdays ${stamp}`, `Mia has swimming on Tuesday ${stamp}`, `Mia swims every Tuesday ${stamp}`];
    expect((await runBackendPython(PROPOSALS, [unsure, first, second, merged], { as: account.username })).trim()).toBe('True');

    // Only the question about the entry is worth a line under "Waiting for you"; a merge can wait on its page.
    await page.goto('/waiting');
    await expect(page.getByRole('heading', { name: `Should I remember this? ${unsure}` })).toBeVisible();
    await expect(page.getByText(merged)).toHaveCount(0);

    await page.goto('/memory');
    const question = page.getByRole('region', { name: 'Should I remember this?' });
    await expect(question).toContainText('You said: “Keep it short”');
    // Until the answer, neither is in memory.
    await expect(page.getByRole('region', { name: 'Other' })).not.toContainText(unsure);
    await question.getByRole('button', { name: `Remember: ${unsure}` }).click();
    await expect(question).toHaveCount(0);
    await expect(page.getByText(unsure).first()).toBeVisible();

    const merge = page.getByRole('region', { name: 'These say nearly the same. One instead?' });
    await expect(merge.getByRole('list', { name: /Instead of/ })).toContainText(first);
    await merge.getByRole('button', { name: `Merge: ${merged}` }).click();
    await expect(merge).toHaveCount(0);
    await expect(page.getByText(merged).first()).toBeVisible();
    await expect(page.getByText(first)).toHaveCount(0);
    await expect(page.getByText(second)).toHaveCount(0);

    await page.goto('/waiting');
    await expect(page.getByText(/^Nothing needs you\./)).toBeVisible();
  });
});
