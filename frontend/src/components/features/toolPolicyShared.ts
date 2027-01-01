import type { MCPBuiltin as RegistryBuiltin } from '../../types';

/** A registry row with what applies once the blanket modes (JAN-359) are taken into account. */
export type PolicyTool = RegistryBuiltin & { effective_unattended_allowed?: boolean; effective_chat_asks?: boolean };

/** A tool whose outside service is not connected is not shown, unless it is already picked somewhere. */
export const isShown = (tool: { id: string; available?: boolean }, picked: string[] = []) =>
  tool.available !== false || picked.includes(tool.id);

/** A lock lifted by the owner's "Unattended: Allow everything" mode (image generation, JAN-359) no longer counts. */
export const isLocked = (tool: PolicyTool) => !!tool.locked_reason && !tool.effective_unattended_allowed;

/** Core tools are in every run, so there is nothing to pick. Locked tools are never available to triggers; one already picked stays visible, marked, so it can be unchecked. */
export const isOfferedToTriggers = (tool: PolicyTool, picked: string[]) =>
  !tool.always_on && (picked.includes(tool.id) || (isShown(tool) && !isLocked(tool)));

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
