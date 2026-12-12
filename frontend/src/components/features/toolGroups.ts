import type { components } from '../../generated/api';
import type { MCPBuiltin } from '../../types';

export type MCPToolCategory = components['schemas']['MCPToolCategory'];

export interface ToolService<T extends MCPBuiltin = MCPBuiltin> {
  name: string;
  tools: T[];
}

export interface ToolGroup<T extends MCPBuiltin = MCPBuiltin> {
  category: MCPToolCategory;
  services: ToolService<T>[];
}

const OTHER: MCPToolCategory = { id: 'other', name: 'Other tools', description: 'Tools no category claims', read: {}, write: {} };

/**
 * Files tools under their category and service card, keeping the server's order (categories as listed,
 * services and lines in first-seen order). A tool whose category the server did not list goes to a
 * trailing "Other tools" group instead of vanishing; empty categories are left out.
 */
export const groupTools = <T extends MCPBuiltin>(tools: T[], categories: MCPToolCategory[]): ToolGroup<T>[] => {
  const known = new Set(categories.map((category) => category.id));
  const groups = new Map<string, ToolGroup<T>>();
  for (const category of [...categories, OTHER]) groups.set(category.id, { category, services: [] });

  for (const tool of tools) {
    const group = groups.get(known.has(tool.category) ? tool.category : OTHER.id);
    if (!group) continue;
    let service = group.services.find((candidate) => candidate.name === tool.service);
    if (!service) {
      service = { name: tool.service, tools: [] };
      group.services.push(service);
    }
    service.tools.push(tool);
  }
  return [...groups.values()].filter((group) => group.services.length > 0);
};
