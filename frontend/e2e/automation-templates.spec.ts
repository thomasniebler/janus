import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

/**
 * A ready-made automation is only suggested: the user reads its card, approves it, and only then does it exist as
 * an automation. The mail template needs a mailbox, so the throwaway user gets one; it points at a made-up server
 * and is switched off again at the end.
 */
const MAILBOX = `
db.add(models.EmailAccount(
    user_id=user.id, name=f"E2E template inbox {user.id}", email=f"templates-{user.id}@e2e.example",
    imap_server="imap.e2e.invalid", username=f"templates-{user.id}@e2e.example", password="unused", is_active=True,
))
db.commit()
`;
const MAILBOX_OFF = `
db.query(models.EmailAccount).filter_by(user_id=user.id).update({"is_active": False})
db.commit()
`;

test.describe('Automation templates', () => {
  test.use({ asThrowawayUser: true });

  test('without a connected service no template is offered', async ({ page }) => {
    await page.goto('/automations');
    await expect(page.getByRole('heading', { name: 'Cost and limits' })).toBeVisible();
    await expect(page.getByTestId('automation-templates')).toHaveCount(0);
  });

  test('a template becomes a suggested automation and runs only after approval', async ({ page, account }) => {
    await runBackendPython(MAILBOX, [], { as: account.username });
    try {
      await page.goto('/automations');
      const templates = page.getByTestId('automation-templates');
      await templates.getByRole('button', { name: /^Show \d+$/ }).click();
      const row = templates.getByTestId('automation-template-unanswered-mail');
      await expect(row).toContainText('It never sends mail itself');
      await expect(row).toContainText('Runs at 08:00 (Mon, Tue, Wed, Thu, Fri)');

      await row.getByRole('button', { name: 'Use the template Follow up on unanswered mail' }).click();

      // Nothing runs yet: it waits as a card, which says where it comes from and shows the whole objective.
      await expect(row).toContainText('Waits for your review under Suggested automations');
      const card = page.getByRole('article', { name: 'Follow up on unanswered mail' });
      await expect(card.getByText('From a template')).toBeVisible();
      await expect(card.getByTestId('proposal-objective')).toContainText('Call list_waiting_mail.');
      await expect(page.getByTestId(/^trigger-definition-\d+$/).filter({ hasText: 'Follow up on unanswered mail' })).toHaveCount(0);

      await card.getByRole('button', { name: 'Approve', exact: true }).click();

      await expect(card).toHaveCount(0);
      await expect(page.getByTestId(/^trigger-definition-\d+$/).filter({ hasText: 'Follow up on unanswered mail' })).toBeVisible();
      await expect(row).toContainText('In use');
      await expect(row.getByRole('button', { name: /^Use the template/ })).toHaveCount(0);
    } finally {
      await runBackendPython(MAILBOX_OFF, [], { as: account.username });
    }
  });
});
