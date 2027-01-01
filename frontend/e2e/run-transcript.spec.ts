import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

/*
 * Reading along with a run. The e2e backend has no model and no trigger worker, so the lines are
 * written the way a run writes them: by the real `TranscriptRecorder`, from another process,
 * and read back through the real endpoint by a page that is already open.
 */

const RECORDER = `
from janus.services.agent_loop import ToolCallAction
from janus.services.run_transcript import TranscriptRecorder
run = args[0]
`;

const START = `${RECORDER}
db.add(models.RuntimeTrigger(
    user_id=user.id, trigger_id=run, idempotency_key=run, task_id=run, kind="manual", source=run,
    payload={"objective": "x"}, status="running", attempt_count=1,
))
db.commit()
recorder = TranscriptRecorder(db, user.id, run, f"{run}::step-1")
call = ToolCallAction("search_emails", {"query": "offsite", "api_key": "sk-secret"}, "c1")
recorder.said("I first look for a reply from Dana.")
recorder.tool_started(call)
recorder.tool_finished(call, "1 mail: Re: Offsite in May")
`;

const GO_ON = `${RECORDER}
recorder = TranscriptRecorder(db, user.id, run, f"{run}::step-1")
recorder._attempt = 1
recorder.said("Dana proposes the second week of May.")
db.query(models.RuntimeTrigger).filter_by(trigger_id=run).update({"status": "completed"})
db.commit()
`;

test.describe('Reading along with a run', () => {
  test.use({ asThrowawayUser: true });

  test('an open page shows what the run writes next, without a reload', async ({ page, account }) => {
    const run = `e2e-live-${Date.now()}`;
    await runBackendPython(START, [run], { as: account.username });
    await page.goto(`/automations?tab=runs&kind=trigger&task=${run}`);

    const transcript = page.getByTestId('run-transcript');
    await expect(transcript).toContainText('I first look for a reply from Dana.');
    await expect(transcript).toContainText('Live');
    await expect(transcript).toContainText('Janus is thinking…');
    await transcript.getByRole('button', { name: /^search_emails, done/ }).click();
    await expect(transcript).toContainText('1 mail: Re: Offsite in May');
    await expect(transcript).toContainText('[redacted]');
    await expect(transcript).not.toContainText('sk-secret');

    // On a phone the open run stands above the list, with what it does in sight.
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await expect(transcript.getByText('I first look for a reply from Dana.')).toBeInViewport();

    await runBackendPython(GO_ON, [run], { as: account.username });
    await expect(transcript).toContainText('Dana proposes the second week of May.', { timeout: 15_000 });
    await expect(transcript).not.toContainText('Live', { timeout: 15_000 });
    await expect(transcript).not.toContainText('Janus is thinking…');
  });
});
