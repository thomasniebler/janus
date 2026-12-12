import type { MCPBuiltin as RegistryBuiltin } from '../../types';

/** A registry row with what applies once the blanket modes (JAN-359) are taken into account. */
export type PolicyTool = RegistryBuiltin & { effective_unattended_allowed?: boolean; effective_chat_asks?: boolean };

export const errorMessage = (error: unknown): string => {
  if (error && typeof error === 'object' && 'response' in error) {
    const detail = (error as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof detail === 'string') return detail;
  }
  return 'The change could not be saved.';
};

/** A tool that asks before every call in chat has an In chat switch (JAN-306); the rest run without asking. */
export const hasChatSwitch = (tool: PolicyTool) => (tool.default_chat_mode ?? 'allowed') !== 'allowed';

export const missingIntegrations = (tool: PolicyTool) => tool.required_capabilities.join(', ');
export const notConnectedMessage = (tool: PolicyTool) =>
  `Not connected yet (${missingIntegrations(tool)}); Janus cannot use it anywhere until it is.`;

/** The tool that speaks for a whole card when every line of it is missing the same integration. */
export const sharedNotConnected = (tools: PolicyTool[]): PolicyTool | null =>
  tools.length > 1 &&
  tools.every((tool) => tool.connected === false && missingIntegrations(tool) === missingIntegrations(tools[0]))
    ? tools[0]
    : null;
