import { describe, expect, it } from 'vitest';
import { toolRegistrySample } from './triggers/triggerFixtures';
import { groupTools } from './toolGroups';

describe('groupTools', () => {
  it('files tools by category and merges the lines of one service into one card', () => {
    const groups = groupTools(toolRegistrySample.builtins, toolRegistrySample.categories);

    const messaging = groups.find((group) => group.category.id === 'messaging');
    expect(messaging?.services.map((service) => service.name)).toEqual(['Mailbox']);
    expect(messaging?.services[0].tools.map((tool) => tool.id)).toEqual(['mail', 'mail.processing', 'mail.send']);
  });

  it('keeps the category order of the server and leaves out empty categories', () => {
    const groups = groupTools(toolRegistrySample.builtins, toolRegistrySample.categories);

    expect(groups.map((group) => group.category.id)).toEqual(['messaging', 'planning', 'knowledge', 'automation', 'janus']);
    expect(groupTools([], toolRegistrySample.categories)).toEqual([]);
  });

  it('shows a tool with an unknown category under "Other tools" instead of dropping it', () => {
    const stray = { ...toolRegistrySample.builtins[0], id: 'stray', category: 'from-the-future', service: 'Stray' };

    const groups = groupTools([stray], toolRegistrySample.categories);

    expect(groups).toHaveLength(1);
    expect(groups[0].category.name).toBe('Other tools');
    expect(groups[0].services[0].tools[0].id).toBe('stray');
  });
});
