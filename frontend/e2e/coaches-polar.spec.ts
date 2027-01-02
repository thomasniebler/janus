import { runBackendPython } from './backendSeed';
import { E2E_BASE_URL, E2E_FAKE_UPSTREAM_PORT, E2E_FAKE_UPSTREAM_URL } from './env';
import { startFakeUpstream, type FakeHandler, type FakeUpstream } from './fake-upstream';
import { expect, test } from './fixtures';

test.use({ asThrowawayUser: true });

const today = () => new Date().toISOString().slice(0, 10);

/** The fake Polar: sign-in, registration, one invented run of today and no nights. */
const fakePolar: FakeHandler = (request) => {
  const call = `${request.method} ${new URL(request.url, E2E_FAKE_UPSTREAM_URL).pathname}`;
  const run = {
    id: 'e2e-run', start_time: `${today()}T00:12:00`, duration: 'PT47M', distance: 6800, heart_rate: { average: 148 }, detailed_sport_info: 'RUNNING',
  };
  const answers: Record<string, unknown> = {
    'POST /polar/v2/oauth2/token': { access_token: 'e2e-polar-token', token_type: 'bearer', x_user_id: 4711 },
    'POST /polar/v3/users': { 'polar-user-id': 4711 },
    'GET /polar/v3/exercises': [run],
    'GET /polar/v3/users/sleep': { nights: [] },
    'DELETE /polar/v3/users/4711': {},
  };
  return call in answers ? { json: answers[call] } : undefined;
};

let upstream: FakeUpstream;

test.beforeAll(async () => {
  upstream = await startFakeUpstream(E2E_FAKE_UPSTREAM_PORT, fakePolar);
});

test.afterAll(async () => {
  await upstream?.close();
});

test('a run from a Polar watch is filled in, rated, taken back, and the watch disconnected', async ({ page, account }) => {
  await page.route('https://flow.polar.com/**', async (route) => {
    const authorize = new URL(route.request().url());
    expect(authorize.searchParams.get('redirect_uri')).toBe(`${E2E_BASE_URL}/api/polar/callback`);
    const callback = new URL(`${E2E_BASE_URL}/api/polar/callback`);
    callback.searchParams.set('code', 'e2e-code');
    callback.searchParams.set('state', authorize.searchParams.get('state') ?? '');
    await route.fulfill({ status: 302, headers: { location: callback.toString() } });
  });
  await page.goto('/coaches');
  await page.getByRole('button', { name: 'New coach' }).click();
  await page.getByLabel('What is the coach for?').fill('E2E Jogging');
  await page.getByRole('button', { name: 'Start coach' }).click();

  const card = page.getByRole('region', { name: 'E2E Jogging' });
  await card.getByText('Settings and limits').click();
  await card.getByRole('button', { name: 'Connect Polar' }).click();
  await expect(page.getByText(/Polar is connected/)).toBeVisible({ timeout: 15_000 });

  // The evening comes: the minutes are already there, so only the feeling is asked.
  await runBackendPython(
    'from datetime import datetime\nfrom janus.coaches import rhythm as coach_rhythm\ncoach_rhythm.run_due(db, datetime.fromisoformat(args[0]))\nprint("{}")\n',
    [`${today()}T23:00:00`],
    { as: account.username },
  );
  await page.reload();
  const question = card.getByRole('region', { name: 'Question' });
  await expect(question.getByText('47 min, 6.8 km, pulse 148')).toBeVisible();
  await question.getByRole('radio', { name: 'Easy' }).click();
  await question.getByRole('button', { name: 'Save' }).click();
  await expect(card.getByText('47 min done, 6.8 km, pulse 148, easy · Polar')).toBeVisible();

  await card.getByRole('button', { name: 'Correct today' }).click();
  await card.getByRole('button', { name: 'Wrong run' }).click();
  await expect(card.getByText(/· Polar$/)).toHaveCount(0);

  await card.getByRole('region', { name: 'Polar' }).getByRole('button', { name: 'Disconnect' }).click();
  await expect(card.getByRole('region', { name: 'Polar' })).toHaveCount(0);
  expect(upstream.requests.some((request) => request.method === 'DELETE' && request.url === '/polar/v3/users/4711')).toBe(true);
});
