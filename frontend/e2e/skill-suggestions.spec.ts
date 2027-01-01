import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

// Skill suggestions: the nightly memory review writes a skill for what the user keeps asking for (seeded here, as no
// model answers in this suite). Memory -> Skills shows what it is for and what would change; one press saves it,
// "Change it" opens the editor, "Not useful" closes it for good. The library is shared by the instance, so only an
// admin sees suggestions and write controls. Every test runs as its own throwaway user.

test.use({ asThrowawayUser: true });

const seed = (name: string, { admin = true, extend = false } = {}) => `
from janus import models
from janus.time_utils import utcnow
user.is_admin = ${admin ? 'True' : 'False'}
skill_id = None
if ${extend ? 'True' : 'False'}:
    skill = models.AgentSkill(name="${name}", description="E2E", content="Old steps", license="MIT")
    db.add(skill)
    db.flush()
    skill_id = skill.id
db.add(models.SkillSuggestion(user_id=user.id, goal="File invoices as tasks", name="${name}", description="When invoices arrive",
    summary=["One task per invoice"], content="Search all mailboxes.", extends_skill_id=skill_id, message_ids=[], chats=6,
    last_asked_at=utcnow(), created_at=utcnow()))
db.commit()
print("ok")
`;

const skillText = (name: string) => `
from janus import models
print([row.content for row in db.query(models.AgentSkill).filter_by(name="${name}")])
`;

const forget = (name: string) => `
from janus import models
db.query(models.AgentSkill).filter_by(name="${name}").delete()
db.commit()
print("ok")
`;

test('a suggested skill is read and saved with one press', async ({ page, account }) => {
  const name = `e2e-suggested-${Date.now()}`;
  const as = { as: account.username };
  await runBackendPython(seed(name), [], as);
  // The old address of the library still leads there.
  await page.goto('/settings?tab=skills');
  await expect(page).toHaveURL(/\/memory\?tab=skills/);

  const card = page.getByTestId('skill-suggestions');
  await expect(card).toContainText('File invoices as tasks');
  await expect(card).toContainText('You asked for this in 6 chats');
  await expect(card).toContainText('One task per invoice');
  await expect(card.getByText('Search all mailboxes.')).toBeHidden();
  await card.getByText('Read the whole skill').click();
  await expect(card.getByText('Search all mailboxes.')).toBeVisible();

  await card.getByRole('button', { name: 'Save skill' }).click();
  await expect(card).toHaveCount(0);
  await expect(page.getByRole('row').filter({ hasText: name })).toBeVisible();
  await runBackendPython(forget(name), [], as);
});

test('a suggestion that extends a skill is changed in the editor and replaces its text', async ({ page, account }) => {
  const name = `e2e-extend-${Date.now()}`;
  const as = { as: account.username };
  await runBackendPython(seed(name, { extend: true }), [], as);
  await page.goto('/memory?tab=skills');

  const card = page.getByTestId('skill-suggestions');
  await expect(card).toContainText(`Changes your skill ${name}`);
  await card.getByRole('button', { name: 'Change it' }).click();
  await expect(page.getByLabel('Name')).toHaveValue(name);
  await page.getByPlaceholder('# Skill instructions').fill('My own steps');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(card).toHaveCount(0);
  expect((await runBackendPython(skillText(name), [], as)).trim()).toBe("['My own steps']");
  await runBackendPython(forget(name), [], as);
});

test('what is not useful goes for good, and the threshold is kept', async ({ page, account }) => {
  await runBackendPython(seed(`e2e-useless-${Date.now()}`), [], { as: account.username });
  await page.goto('/memory?tab=skills');
  const card = page.getByTestId('skill-suggestions');
  const threshold = page.getByLabel('Suggest a skill when I ask for the same thing in');
  await expect(threshold).toHaveValue('5');
  await threshold.selectOption('10');
  await expect(card).toHaveCount(0);
  await threshold.selectOption('3');
  await card.getByRole('button', { name: 'Not useful' }).click();
  await expect(card).toHaveCount(0);
  await page.reload();
  await expect(threshold).toHaveValue('3');
  await expect(card).toHaveCount(0);
});

test('a non-admin reads the skill library without write controls or suggestions', async ({ page, account }) => {
  await runBackendPython(seed(`e2e-member-${Date.now()}`, { admin: false }), [], { as: account.username });
  await page.goto('/memory?tab=skills');

  await expect(page.getByRole('heading', { name: 'Skills' })).toBeVisible();
  await expect(page.getByText(/only admins can change them/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'New Skill' })).toHaveCount(0);
  await expect(page.getByText('Import from GitHub community catalog')).toHaveCount(0);
  await expect(page.getByTestId('skill-suggestions')).toHaveCount(0);
});
