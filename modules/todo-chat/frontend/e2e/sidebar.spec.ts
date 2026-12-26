import { expect, test } from '@playwright/test';
import { callsOf, emit, openSidebar } from './shell';

test('logs in', async ({ page }) => {
  await openSidebar(page, { connected: false });

  await expect(page.getByLabel('Adresse von Janus')).toHaveValue('http://janus.test:8080');
  await page.getByLabel('Benutzername').fill('demo');
  await page.getByLabel('Passwort').fill('geheim');
  await page.getByRole('button', { name: 'Anmelden' }).click();

  await expect(page.getByRole('heading', { name: 'Alles erledigt' })).toBeVisible();
  expect(await callsOf(page, 'login')).toEqual([{ baseUrl: 'http://janus.test:8080', username: 'demo', password: 'geheim' }]);
});

test('adds a task from one line with its day and urgency', async ({ page }) => {
  await openSidebar(page);
  await expect(page.getByRole('heading', { name: 'Alles erledigt' })).toBeVisible();

  await page.keyboard.press('n');
  await page.keyboard.type('Zahnarzt morgen !hoch');
  await expect(page.getByRole('button', { name: 'Kein Datum, Text behalten' })).toHaveText('27. Dezember ×');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Morgen' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Zahnarzt 27. Dez' })).toBeVisible();
  expect(await callsOf(page, 'create_local_task')).toEqual([{ title: 'Zahnarzt', parentTaskId: null, urgency: 'high', dueAt: '2026-12-27T11:00:00.000Z' }]);
});

test('edits a task in the list', async ({ page }) => {
  await openSidebar(page, { tasks: [{ title: 'Steuererklärung' }] });
  await page.getByRole('button', { name: 'Steuererklärung', exact: true }).click();

  await page.getByRole('button', { name: '+ Datum' }).click();
  await page.getByLabel('Anderer Tag').fill('Montag');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Nächste 7 Tage' })).toBeVisible();

  await page.getByRole('button', { name: '+ Schritt' }).click();
  await page.getByLabel('Neuer Schritt').fill('Belege sortieren');
  await page.keyboard.press('Enter');
  await expect(page.getByText('0 von 1 · 28. Dez')).toBeVisible();

  await page.keyboard.press('Escape');
  await expect(page.getByLabel('Neuer Schritt')).toBeHidden();

  await page.getByLabel('Notizen').fill('Blauer Ordner');
  await page.keyboard.press('Escape');
  await expect(page.getByLabel('Notizen')).toBeHidden();
  await page.getByRole('button', { name: /^Steuererklärung/ }).click();
  await expect(page.getByLabel('Notizen')).toHaveValue('Blauer Ordner');
  expect(await callsOf(page, 'hide_sidebar')).toEqual([]);
});

test('checks a task off and takes it back', async ({ page }) => {
  await openSidebar(page, { tasks: [{ title: 'Fahrrad', status: 'In Progress' }, { title: 'Blumen' }] });

  await page.getByRole('button', { name: '„Fahrrad“ abhaken' }).click();
  await expect(page.getByRole('heading', { name: 'Eine weniger' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Fahrrad/ })).toBeHidden();
  await page.getByRole('button', { name: 'Zurück' }).click();

  await expect(page.getByRole('button', { name: 'Fahrrad in Arbeit' })).toBeVisible();
});

test('asks in words before Janus changes a task', async ({ page }) => {
  await openSidebar(page, { tasks: [{ title: 'Zahnarzt', due_at: '2026-12-29T11:00:00' }] });

  await page.getByLabel('Nachricht').fill('Verschieb den Zahnarzt');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Ich denke nach' })).toBeVisible();
  await emit(page, 'send_chat', { type: 'start' });
  await emit(page, 'send_chat', { type: 'delta', text: 'Mach ich.' });
  await emit(page, 'send_chat', {
    type: 'approval',
    request: { call_id: 'c1', tool_name: 'update_local_task', display_name: 'Local planner', reason: '', args: { task_id: 1, due_at: '2027-01-04T11:00:00' }, args_truncated: false },
  });

  const card = page.getByRole('group', { name: 'Darf ich das ändern?' });
  await expect(card).toContainText('fällig am 4. Januar statt am 29. Dezember');
  await card.getByRole('button', { name: 'Ja, ändern' }).click();
  await expect(card).toBeHidden();
  expect(await callsOf(page, 'answer_approval')).toEqual([{ callId: 'c1', decision: 'approve' }]);

  await emit(page, 'send_chat', { type: 'end' });
  await page.evaluate(() => window.shell.finishChat());
  await expect(page.getByRole('button', { name: 'Senden' })).toBeVisible();
});

test('shows a task added elsewhere', async ({ page }) => {
  await openSidebar(page, { tasks: [{ title: 'Fahrrad' }] });
  await expect(page.getByText('1 Aufgabe offen')).toBeVisible();

  await page.evaluate(() => window.shell.tasks.push({ ...window.shell.tasks[0], id: 2, title: 'Vom Handy' }));
  await emit(page, 'watch_changes', { type: 'changed', domains: ['planner'] });

  await expect(page.getByRole('button', { name: 'Vom Handy', exact: true })).toBeVisible();
});
