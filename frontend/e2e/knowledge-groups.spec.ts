import { runBackendPython } from './backendSeed';
import { expect, test } from './fixtures';

/*
 * Groups in the list of knowledge. No model runs here, so its answer is queued in place of the
 * call; what Janus makes of it, and everything the user does with it, is the app's own.
 */
const SEED = `
import json
from janus.services import knowledge_graph, knowledge_groups, wiki_service

names = ["Heat pump X2", "Energy saving", "Nordlicht Bau", "Travel insurance", "Lisbon", "Porto",
         "Newsletter team", "Order desk", "Clara Peters", "Intervals"]
for name in names:
    entity = models.KnowledgeEntity(
        user_id=user.id, name=name, normalized_name=knowledge_graph.normalize_name(name), entity_type="concept")
    db.add(entity)
    db.flush()
    wiki_service.create_page(db, user.id, wiki_service.ENTITY, entity.id)
db.commit()

ANSWER = {"groups": [{"name": "Home", "entries": [1, 2, 3]}, {"name": "Travel", "entries": [4, 5, 6]}], "put_away": [7, 8]}

class Fake:
    llm = property(lambda self: self)
    def invoke(self, prompt):
        return type("Message", (), {"content": json.dumps(ANSWER)})()

knowledge_groups.llm_service.build_llm_service = lambda *args, **kwargs: Fake()
assert knowledge_groups.suggest(db, user.id, None).suggested == 2
`;

test.describe('Groups of knowledge', () => {
  test.use({ asThrowawayUser: true });

  test('Janus suggests groups; the user changes one, puts the rest away, and moves an entry by hand', async ({ page, account }) => {
    await runBackendPython(SEED, [], { as: account.username });

    await page.goto('/memory?tab=topics&view=knowledge');
    const offer = page.getByRole('region', { name: 'Suggested groups' });
    await expect(offer).toContainText('2 groups for 6 entries. 2 entries only came up in passing');
    await offer.getByRole('button', { name: 'Look at it' }).click();
    await page.getByRole('textbox', { name: 'Name of Home' }).fill('Home and building');
    await page.getByRole('button', { name: 'Leave out Energy saving' }).click();
    await page.getByRole('button', { name: 'Use all groups' }).click();
    await page.getByRole('button', { name: 'Put away', exact: true }).click();
    await expect(page.getByText('Everything is answered.')).toBeVisible();
    await page.getByRole('button', { name: 'All knowledge' }).click();

    const home = page.getByRole('region', { name: 'Home and building' });
    const rest = page.getByRole('region', { name: 'Not in a group yet' });
    await expect(home.getByRole('button', { name: /^Home and building 2/ })).toBeVisible();
    await expect(page.getByRole('region', { name: 'Put away' })).toContainText('2');
    await rest.getByRole('button', { name: /^Not in a group yet/ }).click();
    await rest.getByRole('button', { name: /^Energy saving/ }).click();

    const entry = page.getByTestId('entry-page');
    await entry.getByRole('button', { name: 'Put into a group' }).click();
    await entry.getByRole('button', { name: /^Home and building/ }).click();
    await expect(entry.getByRole('button', { name: 'Take out Home and building' })).toBeVisible();

    // What is put away is still found, and comes back.
    await entry.getByRole('button', { name: 'All knowledge' }).click();
    await page.getByRole('textbox', { name: 'Search topics and knowledge' }).fill('newsletter');
    await page.getByRole('list', { name: 'Knowledge found' }).getByRole('button', { name: /^Newsletter team/ }).click();
    await entry.getByRole('button', { name: 'Bring back' }).click();
    await expect(entry.getByRole('region', { name: 'Came up in' })).toBeVisible();
  });
});
