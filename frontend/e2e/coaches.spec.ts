import type { Page } from '@playwright/test';
import { lastJsonLine, runBackendPython } from './backendSeed';
import { E2E_BASE_URL, E2E_FAKE_UPSTREAM_PORT, E2E_FAKE_UPSTREAM_URL } from './env';
import { startFakeUpstream, type FakeHandler, type FakeUpstream } from './fake-upstream';
import { expect, test } from './fixtures';

test.use({ asThrowawayUser: true });

const DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive';
const SHEET_ID = 'e2e-sheet-000000000000000000000000';
const NOTES_ID = 'e2e-notes-000000000000000000000000';
const DAY_MS = 86_400_000;
const iso = (day: number) => new Date(day).toISOString().slice(0, 10);

/** Monday of this week, in UTC like the test's browser and backend. */
const thisMonday = () => {
  const today = Date.parse(iso(Date.now()));
  return today - ((new Date(today).getUTCDay() + 6) % 7) * DAY_MS;
};

type Cell = string | number;

/** An invented plan: 40 minutes every day, this week and the next. */
const planRows = (): Cell[][] => {
  const header = ['Week', 'From', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su', 'Actual (min)', 'Feedback'];
  const week = (start: number): Cell[] => [1, iso(start), 40, 40, 40, 40, 40, 40, 40, '', ''];
  return [header, week(thisMonday()), week(thisMonday() + 7 * DAY_MS)];
};

let rows: Cell[][] = [];
/** What the consent screen was asked for; the fake grants all of it. */
let askedScopes = '';

const position = (cell: string): [number, number] => [Number(cell.slice(1)) - 1, cell.charCodeAt(0) - 65];
const cellOf = (range: string) => range.split('!')[1];

/** The fake Google: sign-in, two spreadsheets found by any search, one of them with a plan, and its cells. */
const fakeGoogle: FakeHandler = (request) => {
  const url = new URL(request.url, E2E_FAKE_UPSTREAM_URL);
  const path = decodeURIComponent(url.pathname);
  if (path === '/google/token') {
    return { json: { access_token: 'e2e-access', refresh_token: 'e2e-refresh', expires_in: 3599, token_type: 'Bearer', scope: askedScopes } };
  }
  if (path === '/google/oauth2/v3/userinfo') return { json: { sub: 'e2e-coach-subject', email: 'coach-owner@example.com' } };
  if (path === '/google/drive/v3/files') {
    const files = [
      { id: NOTES_ID, name: 'E2E shopping', modifiedTime: '2026-01-03T10:00:00Z' },
      { id: SHEET_ID, name: 'E2E training plan', modifiedTime: '2026-01-02T10:00:00Z' },
    ];
    return { json: { files } };
  }
  const notes = path.split(`/v4/spreadsheets/${NOTES_ID}`)[1];
  if (notes === '') return { json: { properties: { title: 'E2E shopping' }, sheets: [{ properties: { title: 'List' } }] } };
  if (notes) return { json: { valueRanges: [{ values: [['Bread'], ['Milk']] }] } };
  const sheet = path.split(`/v4/spreadsheets/${SHEET_ID}`)[1];
  if (sheet === '') return { json: { properties: { title: 'E2E training plan' }, sheets: [{ properties: { title: 'Year' } }] } };
  if (sheet === '/values:batchGet') {
    const found = url.searchParams.getAll('ranges').map((range) => {
      if (cellOf(range).includes(':')) return { range, values: rows };
      const [row, column] = position(cellOf(range));
      return { range, values: [[rows[row]?.[column] ?? '']] };
    });
    return { json: { valueRanges: found } };
  }
  if (sheet === '/values:batchUpdate') {
    const { data } = JSON.parse(request.body) as { data: { range: string; values: Cell[][] }[] };
    for (const { range, values } of data) {
      const [row, column] = position(cellOf(range));
      rows[row][column] = values[0][0];
    }
    return { json: {} };
  }
  return sheet?.startsWith('/values/') ? { json: { values: rows } } : undefined;
};

let upstream: FakeUpstream;

test.beforeAll(async () => {
  upstream = await startFakeUpstream(E2E_FAKE_UPSTREAM_PORT, fakeGoogle);
});

test.afterAll(async () => {
  await upstream?.close();
});

test.beforeEach(() => {
  rows = planRows();
});

/** What the scheduler does on its next tick, at the given UTC time. */
const tick = async (username: string, at: string) =>
  runBackendPython(
    `
from datetime import datetime
from janus.coaches import rhythm as coach_rhythm
coach_rhythm.run_due(db, datetime.fromisoformat(args[0]))
print("{}")
`,
    [at],
    { as: username },
  );

const CONNECT_GOOGLE = `
from janus.services import oauth_connection_service
oauth_connection_service.upsert_connection(
    db, user.id, "google", account_email="coach-owner@example.com", credentials="{}", scopes=[]
)
db.commit()
`;

const allowDrive = async (page: Page) => {
  await page.route('https://accounts.google.com/**', async (route) => {
    const authorize = new URL(route.request().url());
    askedScopes = authorize.searchParams.get('scope') ?? '';
    expect(askedScopes.split(' ')).toContain(DRIVE_SCOPE);
    const callback = new URL(`${E2E_BASE_URL}/api/connections/google/callback`);
    callback.searchParams.set('code', 'e2e-code');
    callback.searchParams.set('state', authorize.searchParams.get('state') ?? '');
    await route.fulfill({ status: 302, headers: { location: callback.toString() } });
  });
  await page.getByRole('button', { name: 'Allow Google Drive' }).click();
  await expect(page.getByText(/Google Drive: allowed/)).toBeVisible({ timeout: 15_000 });
};

test('a coach on a Google sheet asks in the evening, writes the report down and shortens the next week', async ({ page, account }) => {
  // The sheet is offered once Google is connected; Drive is still not allowed.
  await runBackendPython(CONNECT_GOOGLE, [], { as: account.username });
  await page.goto('/coaches');
  await page.getByRole('button', { name: 'New coach' }).click();
  await allowDrive(page);

  await page.goto('/coaches');
  await page.getByRole('button', { name: 'New coach' }).click();
  // The latest sheets are there at once, and the one with a plan says so.
  await expect(page.getByRole('button', { name: /E2E shopping No weekly plan found/ })).toBeVisible();
  await page.getByRole('button', { name: /E2E training plan Plan found: 2 weeks/ }).click();
  await expect(page.getByText(/I found 2 weeks/)).toBeVisible();
  await page.getByLabel('What is the coach for?').fill('E2E Running');
  await page.getByRole('button', { name: 'Start coach' }).click();

  const card = page.getByRole('region', { name: 'E2E Running' });
  await expect(card.getByRole('heading', { name: 'This week' })).toBeVisible();

  // The evening comes: the question is on the page, and the answer lands in the sheet.
  await tick(account.username, `${iso(Date.now())}T23:00:00`);
  await page.reload();
  const question = card.getByRole('region', { name: 'Question' });
  await question.getByRole('radio', { name: 'Shorter' }).click();
  await question.getByLabel('How much (min)').fill('10');
  await question.getByRole('radio', { name: 'Easy' }).click();
  await question.getByRole('button', { name: 'Save' }).click();
  await expect(question).toHaveCount(0);
  // The page hears of the stored answer before the sheet has it.
  await expect.poll(() => rows[1][9]).toBe(10);
  await expect.poll(() => String(rows[1][10])).toContain('10/40');

  // The week is over: far less was done than planned, so the next one gets shorter in the sheet.
  await tick(account.username, `${iso(thisMonday() + 7 * DAY_MS)}T13:00:00`);
  expect(rows[2].slice(2, 9)).not.toEqual(Array(7).fill(40));
  const shortened = rows[2].slice(2, 9).filter((cell) => cell !== 40).length;
  await page.reload();
  const undo = card.getByRole('button', { name: /^Undo the shortening of/ });
  await expect(undo).toHaveCount(shortened);
  await undo.first().click();
  await expect(undo).toHaveCount(shortened - 1);
  expect(rows[2].slice(2, 9).filter((cell) => cell !== 40)).toHaveLength(shortened - 1);
});

test('a coach without a sheet is started, reported to, paused and deleted', async ({ page, account }) => {
  await page.goto('/coaches');
  await page.getByRole('button', { name: 'New coach' }).click();
  // Without a Google account there is no choice to make: the plan is a weekly number.
  await expect(page.getByRole('radio', { name: 'From a Google Sheet' })).toHaveCount(0);
  await page.getByLabel('What is the coach for?').fill('E2E Guitar');
  await page.getByRole('button', { name: 'Start coach' }).click();

  const card = page.getByRole('region', { name: 'E2E Guitar' });
  await card.getByRole('button', { name: 'Report today' }).click();
  await card.getByRole('radio', { name: 'As planned' }).click();
  await card.getByRole('button', { name: 'Save' }).click();
  await expect(card.getByRole('button', { name: 'Save' })).toHaveCount(0);
  const stored = lastJsonLine<number[]>(
    await runBackendPython('import json\nprint(json.dumps([row.actual for row in db.query(models.CoachCheckin).join(models.Coach).filter(models.Coach.user_id == user.id)]))', [], { as: account.username }),
  );
  expect(stored).toEqual([20]);

  await card.getByRole('button', { name: 'Pause' }).click();
  await expect(card.getByRole('button', { name: 'Go on' })).toBeVisible();
  await card.getByText('Settings and limits').click();
  await card.getByRole('button', { name: 'Delete coach' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete coach' }).click();
  await expect(card).toHaveCount(0);
});
