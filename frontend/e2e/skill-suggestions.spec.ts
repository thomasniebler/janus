import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

// JAN-407: skill suggestions. Three seeded chat turns (written by the real models, as the chat
// handler would) used the same tools in the same order, each after a user request. Settings -> Skills
// offers that routine with what the user asked; "Draft skill" opens the skill editor with the
// designer's goal prefilled (nothing is saved), and "Not now" hides it. A routine that grows a skill
// already in the library is offered as an extension of that skill instead. Every test runs as its own throwaway user. The skill library is
// shared by the instance, so only an admin sees suggestions and the write controls: the drafting
// test promotes its user, the read-only test keeps a plain member.

test.use({ asThrowawayUser: true });

const SEED_TURNS = (admin: boolean) => `
from janus import models
user.is_admin = ${admin ? 'True' : 'False'}
for index in range(3):
    conversation = models.Conversation(user_id=user.id, title=f"E2E routine {index}")
    db.add(conversation)
    db.flush()
    db.add(models.ConversationMessage(conversation_id=conversation.id, role=models.MessageRole.USER, content=f"File invoice {index} as a task"))
    db.flush()
    message = models.ConversationMessage(conversation_id=conversation.id, role=models.MessageRole.ASSISTANT, content="done")
    db.add(message)
    db.flush()
    for position, name in enumerate(["e2e_search_mail", "e2e_create_task"]):
        db.add(models.ConversationToolCall(message_id=message.id, position=position, call_id=f"c{position}", tool_name=name, phase="done"))
db.commit()
print("ok")
`;

test('a repeated tool routine is offered as a skill, drafted, and dismissed', async ({ page, account }) => {
  await runBackendPython(SEED_TURNS(true), [], { as: account.username });
  await page.goto('/settings?tab=skills');

  const card = page.getByTestId('skill-suggestions');
  await expect(card).toContainText('e2e_search_mail → e2e_create_task');
  await expect(card).toContainText('In 3 chats');
  await expect(card).toContainText('You asked: “File invoice 0 as a task”');

  await card.getByRole('button', { name: 'Draft skill' }).click();
  const goal = page.getByLabel('What should this skill do?');
  await expect(goal).toHaveValue(/e2e_search_mail -> e2e_create_task/);
  await page.keyboard.press('Escape');

  await card.getByRole('button', { name: 'Not now' }).click();
  await expect(page.getByTestId('skill-suggestions')).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Skills' })).toBeVisible();
  await expect(page.getByTestId('skill-suggestions')).toHaveCount(0);
});

test('a routine that grows a library skill is extended into it and then covered', async ({ page, account }) => {
  const skillName = `e2e-extend-${Date.now()}`;
  await runBackendPython(
    `
from janus import models
user.is_admin = True
db.add(models.AgentSkill(name="${skillName}", description="E2E", content="Call e2e_x_search, then e2e_x_read."))
for index in range(3):
    conversation = models.Conversation(user_id=user.id, title=f"E2E extend {index}")
    db.add(conversation)
    db.flush()
    message = models.ConversationMessage(conversation_id=conversation.id, role=models.MessageRole.ASSISTANT, content="done")
    db.add(message)
    db.flush()
    for position, name in enumerate(["e2e_x_search", "e2e_x_read", "e2e_x_file"]):
        db.add(models.ConversationToolCall(message_id=message.id, position=position, call_id=f"c{position}", tool_name=name, phase="done"))
db.commit()
print("ok")
`,
    [],
    { as: account.username }
  );
  await page.goto('/settings?tab=skills');

  const card = page.getByTestId('skill-suggestions');
  await expect(card).toContainText(`extends the skill ${skillName}`);
  await expect(card.getByRole('button', { name: 'Draft skill' })).toHaveCount(0);
  await card.getByRole('button', { name: `Extend ${skillName}` }).click();
  await expect(page.getByLabel('What should this skill do?')).toHaveValue(new RegExp(`existing skill "${skillName}"`));
  await expect(page.getByLabel('Name')).toHaveValue(skillName);
  // Saving records the routine on the skill, which then covers it: the suggestion is gone.
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByTestId('skill-suggestions')).toHaveCount(0);
  const recorded = await runBackendPython(
    `
from janus import models
print(db.query(models.AgentSkill).filter_by(name="${skillName}").one().source_routines)
`,
    [],
    { as: account.username }
  );
  expect(recorded.trim()).toBe("[['e2e_x_search', 'e2e_x_read', 'e2e_x_file']]");
  await runBackendPython(`
from janus import models
db.query(models.AgentSkill).filter_by(name="${skillName}").delete()
db.commit()
print("ok")
`, [], { as: account.username });
});

test('a non-admin reads the skill library without write controls or suggestions', async ({ page, account }) => {
  await runBackendPython(SEED_TURNS(false), [], { as: account.username });
  await page.goto('/settings?tab=skills');

  await expect(page.getByRole('heading', { name: 'Skills' })).toBeVisible();
  await expect(page.getByText(/only admins can change them/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'New Skill' })).toHaveCount(0);
  await expect(page.getByText('Import from GitHub community catalog')).toHaveCount(0);
  await expect(page.getByTestId('skill-suggestions')).toHaveCount(0);
});
