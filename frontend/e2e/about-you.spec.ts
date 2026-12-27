import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { answerConfirm } from './helpers';

/*
 * Memory -> About you: facts by group, and what Janus learned lately to confirm, change or forget.
 */

/** Facts as the nightly review leaves them: written by Janus, sorted, not yet seen by the user. */
const SEED_LEARNED = `
for summary, category in zip(args[::2], args[1::2]):
    db.add(models.AgentMemoryFact(
        user_id=user.id, summary=summary, category=category or None, source=models.AgentMemorySource.AGENT,
    ))
db.commit()
`;

test.describe('About you', () => {
  test.use({ asThrowawayUser: true });

  test('confirms, changes and forgets what Janus learned', async ({ page, account }) => {
    const seeds = ['E2E Lena is vegetarian', 'people', 'E2E prefers trains', 'likes', 'E2E owns a boat', ''];
    await runBackendPython(SEED_LEARNED, seeds, { as: account.username });
    await page.goto('/memory');
    const questions = page.getByRole('region', { name: 'New: did I get this right?' });
    await expect(questions.getByRole('listitem')).toHaveCount(3);
    await expect(page.getByRole('region', { name: 'People' })).toContainText('E2E Lena is vegetarian');
    await expect(page.getByRole('region', { name: 'Other' })).toContainText('E2E owns a boat');

    await questions.getByRole('button', { name: 'Right: E2E Lena is vegetarian' }).click();
    await expect(questions.getByRole('listitem')).toHaveCount(2);

    await questions.getByRole('button', { name: 'Forget: E2E owns a boat' }).click();
    await answerConfirm(page, 'Forget this?', 'Forget');
    await expect(page.getByText('E2E owns a boat')).toHaveCount(0);

    await questions.getByRole('button', { name: 'Change: E2E prefers trains' }).click();
    await page.getByLabel('Summary').fill('E2E takes the train on Mondays');
    await page.getByLabel('About', { exact: true }).selectOption('Habits');
    await page.getByRole('button', { name: 'Save changes' }).click();
    await expect(questions).toHaveCount(0);

    await page.reload();
    await expect(page.getByRole('region', { name: 'Habits' })).toContainText('E2E takes the train on Mondays');
    await expect(questions).toHaveCount(0);
  });

  test('remembers something new, finds it, and leads to every fact', async ({ page }) => {
    await page.goto('/memory');
    await page.getByLabel('Something to remember').fill('E2E keeps a red kayak');
    await page.getByRole('button', { name: 'Remember' }).click();
    await expect(page.getByRole('region', { name: 'Other' })).toContainText('E2E keeps a red kayak');

    await page.getByLabel('Search what Janus knows').fill('kayak');
    await expect(page.getByRole('region', { name: 'Found' })).toContainText('E2E keeps a red kayak');
    await page.getByRole('link', { name: 'All facts, with their sources' }).click();
    await expect(page.getByRole('heading', { name: 'All facts' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'All facts' })).toHaveAttribute('aria-selected', 'true');
  });
});
