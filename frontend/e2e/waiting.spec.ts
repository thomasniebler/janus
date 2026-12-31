import type { Page } from '@playwright/test';
import { lastJsonLine, runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { LLMStub, lastUserMessage } from './llm-stub';
import { api } from './helpers';

// What waits: a planner change whose reply ended long ago, a question Janus wrote, and a suggestion from a mail.
const SEED = `
import json
from janus import planner_service  # noqa: F401
from janus.services import chat_approvals
from janus.services.conversation_service import ConversationService
from janus.services.local_planner_service import LocalPlannerService

service = ConversationService(db)
thread = service.start_janus_conversation(user.id, title="Groceries", message="I will add it.", options=[], trigger_id="e2e-groceries")
thread.unread = False
service.start_janus_conversation(
    user.id, title="Is the electricity bill paid?", message="Due Friday.", options=["Paid", "Not yet"], trigger_id="e2e-bill"
)
planner = LocalPlannerService(db)
planner._upsert_suggestion(planner._normalize_suggestion_payload(
    user_id=user.id, source=models.PlannerItemSource.EMAIL_AGENT,
    suggestion={"suggestion_type": "task", "title": "E2E sign the contract", "confidence": "high", "reason": "Anna asks for it."}))
db.commit()
chat_approvals.ask(
    user.id, thread.id,
    {"call_id": "e2e-late", "tool_id": "planner.local.write", "tool_name": "create_local_task",
     "display_name": "Change your tasks", "risk_level": "medium", "reason": "Adds and changes tasks."},
    {"title": "E2E buy milk", "description": "Two bottles", "due_at": None},
)
print(json.dumps(thread.id))
`;

const seed = async (page: Page): Promise<number> => {
  const me = (await (await api(page, 'get', '/api/auth/me')).json()) as { username: string };
  return lastJsonLine<number>(await runBackendPython(SEED, [], { as: me.username }));
};

test.describe('Waiting for you', () => {
  const stub = new LLMStub();
  test.use({ asThrowawayUser: true });
  test.beforeAll(() => stub.start());
  test.afterAll(() => stub.stop());
  test.beforeEach(({ adminRequest }) => stub.useAsBackendModel(adminRequest));
  test.afterEach(({ adminRequest }) => LLMStub.resetBackendModel(adminRequest));

  test('the owl leads to one list, and a late approval still runs the call', async ({ page }) => {
    stub.reply((request) => ({
      chunks: [lastUserMessage(request).includes('approval request') ? 'The milk is on your list.' : 'Okay.'],
    }));
    const thread = await seed(page);
    await page.goto('/memory');
    await page.getByRole('link', { name: '3 things need you' }).click();
    await expect(page.getByRole('heading', { level: 1, name: 'Waiting for you' })).toBeVisible();

    const blocking = page.getByRole('region', { name: 'I can’t go on without you' });
    const approval = blocking.getByRole('listitem', { name: 'Change your tasks?' });
    await expect(approval).toContainText('Two bottles');
    await approval.getByRole('button', { name: 'Yes, do it' }).click();
    await expect(approval).toHaveCount(0);

    await page.getByRole('listitem', { name: 'Add “E2E sign the contract” to your tasks?' }).getByRole('button', { name: 'Yes, add it' }).click();
    await blocking.getByRole('listitem', { name: 'Is the electricity bill paid?' }).getByRole('button', { name: 'Skip' }).click();
    await expect(page.getByText(/^Nothing needs you\./)).toBeVisible();

    const tasks = (await (await api(page, 'get', '/api/planner/tasks')).text());
    expect(tasks).toContain('E2E buy milk');
    expect(tasks).toContain('E2E sign the contract');
    await page.goto(`/chat?conversation=${thread}`);
    await expect(page.getByRole('region', { name: 'Thread', exact: true }).getByText('The milk is on your list.')).toBeVisible();
  });

  test('the thread keeps the card, and a phone fits the whole list', async ({ page }) => {
    stub.reply(() => ({ chunks: ['Fine, I leave it.'] }));
    const thread = await seed(page);
    await page.setViewportSize({ width: 390, height: 664 });
    await page.goto('/waiting');
    await expect(page.getByRole('listitem', { name: 'Change your tasks?' })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(`/chat?conversation=${thread}`);
    const pane = page.getByRole('region', { name: 'Thread', exact: true });
    await pane.getByRole('button', { name: 'Deny' }).click();
    await expect(pane.getByText('Fine, I leave it.')).toBeVisible();
    await expect(pane.getByRole('button', { name: 'Deny' })).toHaveCount(0);
  });
});
