import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

// The main chat opens short against the real backend: finished work as fading lines, a few
// messages, and a line where the part begins that came in since the last look. The seed writes what
// a done thread, the condenser and a run of Janus leave behind.

/** A long main chat last looked at a day ago, finished work of different ages, and one new question. */
const SEED = `
from datetime import timedelta
from janus.services.chat_threads import ChatThreadService
from janus.services.conversation_service import ConversationService
from janus.time_utils import utcnow

now = utcnow().replace(tzinfo=None)
Message, Role = models.ConversationMessage, models.MessageRole
main = ChatThreadService(db).main_chat(user.id)
rows = []
for number in range(1, 13):
    for role, text in ((Role.USER, "Question"), (Role.ASSISTANT, "Answer")):
        rows.append(Message(conversation_id=main.id, role=role, content=f"{text} {number}",
                            created_at=now - timedelta(days=3) + timedelta(minutes=number)))
        db.add(rows[-1])
        db.flush()

def finished(title, reply, days):
    thread = models.Conversation(user_id=user.id, parent_id=main.id, title=title,
                                 created_at=now - timedelta(days=days, hours=1), done_at=now - timedelta(days=days))
    thread.messages.append(Message(role=Role.USER, content=f"Please: {title}", created_at=thread.created_at))
    thread.messages.append(Message(role=Role.ASSISTANT, content=reply, created_at=thread.done_at))
    db.add(thread)

finished("Compare winter tyres", "Contact 7, 412 € with fitting", 6)
finished("Renew the passport", "Valid until 2036", 27)
finished("Old car insurance", "Cancelled for the end of the year", 45)
db.add(models.ChatEpisode(user_id=user.id, kind="section", conversation_id=main.id, first_message_id=rows[0].id,
                          last_message_id=rows[1].id, title="Plumber invoice", result="214 € paid on the 18th",
                          result_by="model", happened_at=rows[1].created_at))
main.seen_at = now - timedelta(days=1)
ConversationService(db).start_janus_conversation(
    user.id, title="Electricity bill", message="I found no payment for the bill.",
    options=["Paid", "Remind me on Friday"], trigger_id="e2e-short-main-chat"
)
db.commit()
`;

test.describe('the short main chat', () => {
  test.use({ asThrowawayUser: true });

  test('opens at what is new, with finished work as fading lines above', async ({ page, account }) => {
    await runBackendPython(SEED, [], { as: account.username });
    await page.goto('/chat');
    const transcript = page.getByRole('region', { name: 'Conversation history' });

    // What Janus asked since yesterday is new; a few messages stand above the line, the rest is left out.
    await expect(transcript.getByRole('separator', { name: '1 new since yesterday' })).toBeVisible();
    await expect(transcript.getByRole('button', { name: 'Paid' })).toBeVisible();
    await expect(transcript.getByText('Answer 12')).toBeVisible();
    await expect(transcript.getByText('Question 11')).toBeVisible();
    await expect(transcript.getByText('Question 10')).toHaveCount(0);

    // Finished work of the last month is one line each, the older the dimmer; older work is gone from here.
    const lines = transcript.getByTestId('finished-line');
    await expect(lines).toHaveText([/Renew the passport · Valid until 2036/, /Compare winter tyres · Contact 7/, /Plumber invoice · 214 € paid/]);
    const opacity = (index: number) => lines.nth(index).evaluate((line) => Number(getComputedStyle(line).opacity));
    expect(await opacity(0)).toBeLessThan(await opacity(2));
    await expect(transcript.getByText('Old car insurance')).toHaveCount(0);

    // A finished subject of the chat shows its messages in place; the rest of the chat stays short.
    await transcript.getByRole('button', { name: 'Show messages: Plumber invoice' }).click();
    const original = transcript.getByRole('group', { name: 'Messages of Plumber invoice' });
    await expect(original.getByText('Question 1', { exact: true })).toBeVisible();
    await expect(original.getByText('Answer 1', { exact: true })).toBeVisible();
    await transcript.getByRole('button', { name: 'Show messages: Plumber invoice' }).click();
    await expect(original).toHaveCount(0);

    // Pulling further up at the top brings the earlier messages back.
    await transcript.evaluate((box) => {
      box.scrollTop = 0;
    });
    await transcript.hover();
    await page.mouse.wheel(0, -300);
    await expect(transcript.getByText('Question 1', { exact: true })).toBeAttached();
    await expect(transcript.getByRole('button', { name: 'Show earlier messages' })).toHaveCount(0);

    // A done thread opens from its line, and what was looked at once is not new the next time.
    await transcript.getByRole('button', { name: 'Open thread: Compare winter tyres' }).click();
    await expect(page.getByText('Please: Compare winter tyres')).toBeVisible();
    await page.goto('/chat');
    await expect(transcript.getByText('Answer 12')).toBeVisible();
    await expect(transcript.getByRole('separator')).toHaveCount(0);
  });
});
