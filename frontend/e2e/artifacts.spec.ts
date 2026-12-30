import { lastJsonLine, runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';
import { answerConfirm, api } from './helpers';

/*
 * What Janus made and the user keeps. No model runs here, so the snippet does what the tools
 * do: it saves two versions of a letter through the real service, in a real chat whose reply
 * carries the card. The chat, the panel beside it, the lists and the deletes are the app's own.
 */
const SEED = `
import json
from janus.services import artifacts

topic = models.TrackedTopic(user_id=user.id, slug="flat-move", title="Flat move", origin="manual")
db.add(topic)
db.flush()
chat = models.Conversation(user_id=user.id, title="A letter to the landlord", topic_id=topic.id)
db.add(chat)
db.commit()

def save(text, note=None, artifact=None):
    return artifacts.save(
        db, user.id, kind="text", title="Letter to the landlord", note=note, artifact=artifact,
        content=artifacts.checked_content("text", text), conversation_id=chat.id,
    )

letter = save("Dear landlord, we move out in **May**.")
letter = save("Dear landlord, we move out in **June**.", "moved to June", letter)
reply = models.ConversationMessage(conversation_id=chat.id, role="assistant", content="The letter is ready.")
db.add(reply)
db.flush()
block = artifacts.card(letter)
db.add(models.ConversationUIBlock(
    message_id=reply.id, position=0, block_id=block["id"], block_type="artifact",
    schema_version=1, payload=block,
))
db.commit()
print(json.dumps({"chat": chat.id, "topic": topic.id}))
`;

test.describe('Artifacts', () => {
  test.use({ asThrowawayUser: true });

  test('a letter opens beside its chat with its versions, and outlives the chat', async ({ page, account }) => {
    const { chat, topic } = lastJsonLine<{ chat: number; topic: number }>(await runBackendPython(SEED, [], { as: account.username }));

    await page.goto(`/chat?conversation=${chat}`);
    const card = page.getByRole('region', { name: 'Artifact, Text' });
    await expect(card.getByText('Letter to the landlord')).toBeVisible();
    await expect(card.getByText(/^Version 2, moved to June/)).toBeVisible();
    await expect(card.getByText('Flat move')).toBeVisible();

    await card.getByRole('button', { name: 'Open Letter to the landlord' }).click();
    const letter = page.getByRole('article', { name: 'Letter to the landlord' });
    await expect(letter.getByText('we move out in June')).toBeVisible();
    await letter.getByRole('button', { name: /^Version 1/ }).click();
    await expect(letter.getByText('we move out in May')).toBeVisible();

    // A wish for a change is a message the user finishes; it names the artifact by its number.
    await letter.getByRole('button', { name: 'Ask for a change' }).click();
    await expect(page.getByPlaceholder('Ask a question...')).toHaveValue(/^Please change artifact \d+: $/);

    await api(page, 'delete', `/api/conversations/${chat}`);
    await page.goto(`/memory?tab=topics&topic=${topic}`);
    await page.getByRole('list', { name: 'Artifacts' }).getByRole('link', { name: /Letter to the landlord/ }).click();
    await expect(page).toHaveURL(/tab=artifacts&artifact=\d+/);
    await expect(letter.getByText('we move out in June')).toBeVisible();

    await letter.getByRole('button', { name: 'Delete Letter to the landlord' }).click();
    await answerConfirm(page, 'Delete “Letter to the landlord”?', 'Delete');
    await expect(page.getByText(/^Nothing here yet/)).toBeVisible();
  });

  test('the list searches titles', async ({ page, account }) => {
    await runBackendPython(SEED, [], { as: account.username });
    await page.goto('/memory');
    await page.getByRole('tab', { name: 'Artifacts' }).click();
    const list = page.getByRole('list', { name: 'Artifacts' });
    await expect(list.getByRole('link')).toHaveCount(1);
    await page.getByRole('textbox', { name: 'Search artifacts' }).fill('invoice');
    await expect(page.getByText('No artifact has this in its title.')).toBeVisible();
    await page.getByRole('textbox', { name: 'Search artifacts' }).fill('LANDLORD');
    await expect(list.getByRole('link')).toHaveCount(1);
  });
});
