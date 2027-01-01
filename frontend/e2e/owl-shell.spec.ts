import { expect, test } from './fixtures';
import { runBackendPython } from './backendSeed';
import { api } from './helpers';

// Two suggestions as the mail extractor records them, one event today and one overdue task.
const SEED = `
from datetime import UTC, datetime, timedelta
from janus import planner_service  # noqa: F401
from janus.services.local_planner_service import LocalPlannerService

service = LocalPlannerService(db)
start = datetime.now(UTC) + timedelta(days=1)
for item in (
    {"suggestion_type": "task", "title": "E2E sign the contract", "confidence": "high", "reason": "Anna asks for it."},
    {"suggestion_type": "event", "title": "E2E parents evening", "confidence": "high", "reason": "The date moved.",
     "start_time": start.isoformat(), "end_time": (start + timedelta(hours=1)).isoformat()},
):
    service._upsert_suggestion(service._normalize_suggestion_payload(
        user_id=user.id, source=models.PlannerItemSource.EMAIL_AGENT, suggestion=item))
db.add(models.PlannerTask(user_id=user.id, title="E2E overdue task", due_at=models.utcnow() - timedelta(days=1)))
db.commit()
`;

test.describe('Owl shell (UIv4)', () => {
  // The shell, the planner and the suggestions are the user's own.
  test.use({ asThrowawayUser: true });

  test('the home page asks one question at a time and acts on the answer', async ({ page }) => {
    const me = (await (await api(page, 'get', '/api/auth/me')).json()) as { username: string };
    await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: 'v4' });
    await runBackendPython(SEED, [], { as: me.username });
    await page.goto('/now');

    const question = page.getByRole('region', { name: 'Next question' });
    await expect(page.getByRole('img', { name: 'Janus the owl: 2 things need you' })).toBeVisible();
    await expect(page.getByRole('list', { name: 'Your day ahead' })).toContainText('E2E overdue task');

    // Later moves the first question behind the other one.
    const first = await question.getByRole('heading').textContent();
    await question.getByRole('button', { name: 'Later' }).click();
    await expect(question.getByRole('heading')).not.toHaveText(first!);
    if ((await question.getByRole('heading').textContent())?.includes('parents evening')) {
      await question.getByRole('button', { name: 'Later' }).click();
    }

    await expect(question.getByRole('heading')).toHaveText('Add “E2E sign the contract” to your tasks?');
    await question.getByRole('button', { name: 'Yes, add it' }).click();
    await expect(question.getByRole('heading')).toHaveText('Put “E2E parents evening” in your calendar?');
    await question.getByRole('button', { name: 'No', exact: true }).click();
    await expect(question.getByRole('heading')).toHaveText('Nothing needs you.');

    // The approved task is in the planner, and the widget dashboard is still there.
    await page.getByRole('link', { name: 'All widgets' }).click();
    await expect(page.getByRole('heading', { name: 'Dashboard', exact: true })).toBeVisible();
    await expect(page.getByTestId('dashboard-widget-tasks').getByText('E2E sign the contract')).toBeVisible();
  });

  test('on a phone, every page is reachable and none scrolls sideways', async ({ page }) => {
    await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: 'v4' });
    await page.setViewportSize({ width: 390, height: 664 });
    await page.goto('/now');
    const nav = page.getByRole('navigation', { name: 'Primary' });
    const expectFits = async () =>
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    await expectFits();

    for (const [entry, path] of [['Nest', '/memory'], ['Chat', '/chat']] as const) {
      await nav.getByRole('link', { name: entry }).click();
      await expect(page).toHaveURL(new RegExp(path));
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
      await expectFits();
    }
    // The chat has the screen to itself: its menu button leads back to the other pages.
    await page.getByRole('button', { name: 'Menu' }).click();
    await nav.getByRole('link', { name: 'Day' }).click();
    await expect(page).toHaveURL(/\/day/);
    await expectFits();
    for (const [entry, path] of [['Automations', '/automations'], ['Settings', '/settings'], ['Documentation', '/docs']] as const) {
      await nav.getByRole('button', { name: 'More' }).click();
      await nav.getByRole('link', { name: entry }).click();
      await expect(page).toHaveURL(new RegExp(path));
      await expectFits();
    }

    // No chat beside or below the other pages; the owl's talk bar opens the full-screen one.
    await expect(page.getByRole('complementary', { name: 'Chat with Janus' })).toHaveCount(0);
    await page.goto('/now');
    await page.getByRole('button', { name: 'Talk to Janus' }).click();
    await expect(page).toHaveURL(/\/chat/);
    await expect(page.getByTestId('phone-chat').getByRole('textbox', { name: 'Message' })).toBeInViewport();
  });

  test('five taps on the owl switch its secret mode on and off in every shell', async ({ page }) => {
    for (const version of ['v2', 'v4', 'v5']) {
      await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: version });
      await page.goto('/day');
      const owl = page.locator('svg[data-owl-mood]').first();
      const scene = page.getByTestId('secret-owl');
      await owl.click({ clickCount: 5 });
      await expect(scene).toHaveText("HOO HOO I'M AN OWL");
      await expect(owl).toHaveAttribute('data-owl-mood', 'wild');
      await owl.click({ clickCount: 5 });
      await expect(scene).toHaveText('Fine. Back to work.');
    }
  });

  test('warning and error colours of shared components stay readable on the light ground', async ({ page }) => {
    await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: 'v4' });
    await page.goto('/day');
    const colours = await page.evaluate(() =>
      ['text-red-400', 'text-amber-400'].map((name) => {
        const probe = document.body.appendChild(Object.assign(document.createElement('span'), { className: name }));
        const colour = getComputedStyle(probe).color;
        probe.remove();
        return colour;
      }),
    );
    expect(colours).toEqual(['rgb(179, 38, 30)', 'rgb(138, 75, 0)']);
  });

  test('the secret owl can be heard', async ({ page }) => {
    await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: 'v4' });
    await page.addInitScript(() => {
      const start = OscillatorNode.prototype.start;
      OscillatorNode.prototype.start = function (this: OscillatorNode, when?: number) {
        document.documentElement.dataset.owlAudio = this.context.state;
        start.call(this, when);
      };
    });
    await page.goto('/now');
    await page.locator('svg[data-owl-mood]').first().click({ clickCount: 5 });
    await expect(page.locator('html')).toHaveAttribute('data-owl-audio', /running|suspended/);
  });

  test('in its secret mode the owl chases a word of the page', async ({ page }) => {
    await api(page, 'patch', '/api/auth/me/ui-preference', { ui_version: 'v4' });
    await page.clock.install();
    await page.addInitScript(() => localStorage.setItem('janus.secretOwl', 'on'));
    await page.goto('/now');
    await expect(page.getByRole('link', { name: 'All widgets' })).toBeVisible();
    // Late in every list of chances: a hunt; early in the next one: for a word.
    await page.evaluate(() => {
      const chances = [0.9, 0.1, 0];
      Math.random = () => chances.shift() ?? 0;
    });
    await page.clock.fastForward(40_000);
    const word = await page.getByTestId('secret-owl').locator('[data-prey="word"]').textContent();
    await expect(page.getByRole('main')).toContainText(word!);
    await page.clock.fastForward(5500);
    await expect(page.getByTestId('secret-owl')).toHaveCount(0);
  });
});
