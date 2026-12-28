import { request as playwrightRequest, type APIRequestContext } from '@playwright/test';
import { runBackendPython } from './backendSeed';
import { E2E_BASE_URL } from './env';
import { startFakeUpstream, type FakeUpstream, type RecordedRequest } from './fake-upstream';
import { expect, test } from './fixtures';

// Janus peers and answer tiers. The answering side is driven through the UI: pair a peer, see its
// secret once, and approve an edited answer. The peer itself is a cookie-less request context that
// trades the secret for a bearer token and polls its task over A2A JSON-RPC, so the test checks
// exactly what leaves the instance before and after the approval. The question's run is seeded
// with the backend's own services (as the delegated run would finish), so no model is involved.
// The asking side adds a fake Janus by pairing secret and lists an answer it still waits for.

test.use({ asThrowawayUser: true });

const QUESTION = 'Who leads the VPN migration?';
const DRAFT = 'Tom leads it; the cut-over is on the 14th.';

/** Queue a question for the user's peer and finish its run with the model's JSON reply; prints the task id. */
const SEED_QUESTION = `
import json
from janus import delegation_service as ds
from janus.services import a2a_peer_service as peers

peer = db.query(models.A2APeer).filter(models.A2APeer.user_id == user.id, models.A2APeer.name == args[0]).one()
record = peers.queue_question(db, peer, args[1], llm_provider=None, llm_model=None)
output = json.dumps({"has_context": True, "pointer": "Mail threads from October", "answer": args[2]})
ds.complete_delegation(db, record.id, ds.claim_delegation(db, record.id), "Model: m\\n\\n" + output)
print(record.delegation_id)
`;

const SEED_PENDING = `
from janus.services import a2a_pending_service
agent = db.query(models.A2AAgent).filter(models.A2AAgent.user_id == user.id, models.A2AAgent.name == args[0]).one()
a2a_pending_service.track(db, agent, "remote-task-1", args[1])
db.commit()
`;

/** A peer on another machine: no session cookie, only the A2A endpoints. */
const peerClient = async (): Promise<APIRequestContext> =>
  playwrightRequest.newContext({ baseURL: E2E_BASE_URL, storageState: { cookies: [], origins: [] } });

const getTask = async (peer: APIRequestContext, token: string, id: string) => {
  const response = await peer.post('/api/a2a/rpc', {
    headers: { authorization: `Bearer ${token}` },
    data: { jsonrpc: '2.0', id: 1, method: 'GetTask', params: { id } },
  });
  expect(response.ok(), `GetTask -> ${response.status()} ${await response.text()}`).toBeTruthy();
  return (await response.json()).result as {
    status: { state: string; message?: { parts: { text: string }[] } };
    artifacts?: { parts: { text: string }[] }[];
  };
};

test.describe('Janus peers and answer approval', () => {
  test('a colleague gets only its tier until the owner approves an edited answer', async ({ page, account }) => {
    await page.goto('/settings?tab=tools');
    await page.getByRole('button', { name: 'Pair a peer' }).click();
    await page.getByLabel('Peer name').fill('Anna');
    await page.getByRole('checkbox', { name: /Read local planner/ }).check();
    await page.getByLabel('Sent without asking you').selectOption('existence');
    await page.getByRole('button', { name: 'Pair and show secret' }).click();

    const notice = page.getByTestId('a2a-peer-secret');
    const secret = ((await notice.locator('code').textContent()) ?? '').trim();
    expect(secret).toMatch(/^jpair_/);
    await notice.getByRole('button', { name: 'Done' }).click();
    await expect(page.getByText(secret)).toHaveCount(0);
    expect(await (await page.request.get('/api/a2a/peers')).text()).not.toContain(secret);

    const taskId = (await runBackendPython(SEED_QUESTION, ['Anna', QUESTION, DRAFT], { as: account.username })).trim();
    const peer = await peerClient();
    try {
      const exchange = await peer.post('/api/a2a/token', { data: { client_secret: secret } });
      expect(exchange.ok(), `token exchange -> ${exchange.status()} ${await exchange.text()}`).toBeTruthy();
      const { access_token: token, expires_in: expiresIn } = await exchange.json();
      expect(expiresIn).toBe(3600);

      // Before approval: the existence tier only; neither the pointer nor the draft leaves.
      const waiting = await getTask(peer, token, taskId);
      expect(waiting.status.state).toBe('TASK_STATE_WORKING');
      const waitingText = waiting.status.message?.parts.map((part) => part.text).join('\n') ?? '';
      expect(waitingText).toContain('Has context: yes.');
      expect(waitingText).not.toContain('Mail threads');
      expect(JSON.stringify(waiting)).not.toContain('Tom');

      // The owner sees the question in the approval queue, edits the answer and approves it.
      await page.goto('/settings?tab=tools#peer-questions');
      await page.reload();
      const item = page.getByTestId(/^peer-question-/);
      await expect(item).toContainText(QUESTION);
      await expect(item.getByLabel('Answer to send (edit before approving)')).toHaveValue(/Tom leads it/);
      await item.getByLabel('Answer to send (edit before approving)').fill('Ask Tom, he leads it.');
      await item.getByRole('button', { name: 'Approve and send' }).click();
      await expect(page.getByText('Nothing waits for your approval.')).toBeVisible();

      const answered = await getTask(peer, token, taskId);
      expect(answered.status.state).toBe('TASK_STATE_COMPLETED');
      expect(answered.artifacts?.[0].parts[0].text).toBe('Ask Tom, he leads it.');

      await page.getByText(/What peers asked and got/).click();
      await expect(page.getByText('Sent: Ask Tom, he leads it.')).toBeVisible();
    } finally {
      await peer.dispose();
    }
  });

  test('another Janus is added by pairing secret, and an awaited answer is listed', async ({ page, account }) => {
    const fake: FakeUpstream = await startFakeUpstream(0, (request: RecordedRequest) => {
      if (request.method === 'GET' && request.url === '/.well-known/agent-card.json') {
        return {
          json: {
            name: 'Janus',
            version: '1.0',
            supportedInterfaces: [{ url: `${fake.url}/api/a2a/rpc`, protocolBinding: 'JSONRPC', protocolVersion: '1.0' }],
            skills: [],
          },
        };
      }
      if (request.method === 'POST' && request.url === '/api/a2a/token') {
        const { client_secret: secret } = JSON.parse(request.body) as { client_secret: string };
        if (secret !== 'jpair_e2e_secret') return { status: 401, json: { detail: 'invalid pairing secret' } };
        return { json: { access_token: 'jat_e2e', token_type: 'Bearer', expires_in: 3600 } };
      }
      return undefined;
    });
    try {
      await page.goto('/settings?tab=tools');
      await page.getByRole('button', { name: 'Add remote agent' }).click();
      await page.getByLabel('Name', { exact: true }).fill('Work Janus');
      await page.getByLabel('Agent URL').fill(fake.url);
      await page.getByLabel('Pairing secret from another Janus').check();
      await page.getByLabel('Pairing secret', { exact: true }).fill('jpair_e2e_typo');
      await page.getByRole('button', { name: 'Add and fetch card' }).click();

      const row = page.getByTestId(/^a2a-agent-/);
      await expect(row).toContainText('paired (token renewed automatically)');

      // The mistyped secret is reported at once, and replacing it does not need a new agent.
      await expect(row).toContainText('Not usable yet: the remote agent refused the pairing secret');
      await row.getByRole('button', { name: 'New credential' }).click();
      await row.getByLabel('Pairing secret', { exact: true }).fill('jpair_e2e_secret');
      await row.getByRole('button', { name: 'Save credential' }).click();
      await expect(row).not.toContainText('Not usable yet');
      await row.getByRole('button', { name: 'Switch on' }).click();
      await expect(row.getByRole('button', { name: 'Switch off' })).toBeVisible();
      expect(await (await page.request.get('/api/tools/a2a-agents')).text()).not.toContain('jpair_e2e_secret');

      await runBackendPython(SEED_PENDING, ['Work Janus', 'Who leads the VPN migration?'], { as: account.username });
      await page.reload();
      await expect(page.getByTestId('a2a-pending')).toContainText('Work Janus: Who leads the VPN migration?');
    } finally {
      await fake.close();
    }
  });

  test('a paired Janus may ask back over the connection this one holds', async ({ page }) => {
    // This instance plays both sides: it pairs a peer, then adds itself as a remote agent with that secret.
    await page.goto('/settings?tab=tools');
    await page.getByRole('button', { name: 'Pair a peer' }).click();
    await page.getByLabel('Peer name').fill('My laptop');
    await page.getByRole('button', { name: 'Pair and show secret' }).click();
    const notice = page.getByTestId('a2a-peer-secret');
    const secret = ((await notice.locator('code').textContent()) ?? '').trim();
    await notice.getByRole('button', { name: 'Done' }).click();

    await page.getByRole('button', { name: 'Add remote agent' }).click();
    await page.getByLabel('Name', { exact: true }).fill('Hosted Janus');
    await page.getByLabel('Agent URL').fill(E2E_BASE_URL);
    await page.getByLabel('Pairing secret from another Janus').check();
    await page.getByLabel('Pairing secret', { exact: true }).fill(secret);
    await page.getByRole('button', { name: 'Add and fetch card' }).click();

    const hosted = page.getByTestId(/^a2a-agent-/).filter({ hasText: 'Hosted Janus' });
    const inbound = hosted.getByTestId(/^a2a-inbound-/);
    await expect(inbound).toContainText('May ask me too: off');
    await inbound.getByRole('button', { name: 'Allow…' }).click();
    await inbound.getByRole('checkbox', { name: /Read local planner/ }).check();
    await inbound.getByLabel('Sent without asking you').selectOption('existence');
    await inbound.getByRole('button', { name: 'Allow questions' }).click();
    await expect(inbound).toContainText('May ask me too: on');

    // The connection makes the laptop an agent chat can ask, without an address of its own.
    const laptop = page.getByTestId(/^a2a-agent-/).filter({ hasText: 'My laptop' });
    await expect(async () => {
      await page.reload();
      await expect(laptop.getByText('Connected', { exact: true })).toBeVisible({ timeout: 2_000 });
      await expect(inbound.getByText('Connected', { exact: true })).toBeVisible({ timeout: 2_000 });
    }).toPass({ timeout: 30_000 });
    await expect(laptop.getByRole('button', { name: 'Switch off' })).toBeVisible();

    await inbound.getByRole('button', { name: 'Stop' }).click();
    await expect(inbound).toContainText('May ask me too: off');
  });
});
