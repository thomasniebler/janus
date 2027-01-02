import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

/**
 * An old fact Janus keeps using is asked about once the memory review has marked it. The fact is seeded as the
 * review would leave it: learned long ago, returned by the memory tools many times.
 */
const OLD_FACT = `
from datetime import timedelta
from janus.services import memory_aging
from janus.time_utils import utcnow

now = utcnow().replace(tzinfo=None)
db.add(models.AgentMemoryFact(
    user_id=user.id, summary=args[0], source=models.AgentMemorySource.AGENT,
    created_at=now - memory_aging.AFTER - timedelta(days=20), access_count=12,
))
db.commit()
print(memory_aging.ask(db, user.id, now))
db.commit()
`;

test.describe('Old facts', () => {
  test.use({ asThrowawayUser: true });

  test('Janus asks whether an old fact is still true, and the answer takes the question away', async ({ page, account }) => {
    const summary = `Works at the harbour ${Date.now()}`;
    expect((await runBackendPython(OLD_FACT, [summary], { as: account.username })).trim()).toBe('1');

    await page.goto('/waiting');
    await expect(page.getByRole('heading', { name: `Is this still true? ${summary}` })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Still true' })).toBeVisible();

    await page.goto('/memory');
    const region = page.getByRole('region', { name: 'I keep using these. Are they still true?' });
    await expect(region).toContainText('and have used it 12 times.');
    await region.getByRole('button', { name: `Still true: ${summary}` }).click();
    await expect(region).toHaveCount(0);
    await expect(page.getByText(summary).first()).toBeVisible();

    await page.goto('/waiting');
    await expect(page.getByText(/^Nothing needs you\./)).toBeVisible();
  });
});
