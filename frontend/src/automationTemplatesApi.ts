import api from './lib/httpClient';
import type { components } from './generated/api';

export type AutomationTemplate = components['schemas']['AutomationTemplate'];

const TEMPLATES = '/api/runtime/automation-templates';

/** Under the key of the suggested automations: approving or rejecting one changes what a template says. */
export const automationTemplatesQueryKey = ['trigger-proposals', 'templates'] as const;

/** Ready-made automations: the list, and starting from one. */
export const automationTemplatesApi = {
  /** The templates whose services are connected, with their tools. */
  list: (): Promise<AutomationTemplate[]> => api.get<AutomationTemplate[]>(TEMPLATES).then((response) => response.data),
  /** Saves the template as a suggested automation to review; 409 when the user already has it. */
  use: (id: string): Promise<unknown> =>
    api
      .post(`${TEMPLATES}/${encodeURIComponent(id)}`, { timezone: Intl.DateTimeFormat().resolvedOptions().timeZone })
      .then((response) => response.data),
};
