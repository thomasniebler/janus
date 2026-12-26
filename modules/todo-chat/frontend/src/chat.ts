import type { ApprovalRequest, ChatEvent, ChatMessage, ToolCall } from './types';

function updateReply(messages: ChatMessage[], update: (reply: ChatMessage) => ChatMessage): ChatMessage[] {
  const last = messages[messages.length - 1];
  const reply: ChatMessage = last?.role === 'assistant' ? last : { role: 'assistant', content: '' };
  const before = last?.role === 'assistant' ? messages.slice(0, -1) : messages;
  return [...before, update(reply)];
}

function mergeCall(calls: ToolCall[] = [], call: ToolCall): ToolCall[] {
  return calls.some((known) => known.call_id === call.call_id)
    ? calls.map((known) => (known.call_id === call.call_id ? { ...known, ...call } : known))
    : [...calls, call];
}

/** The transcript after one event of a running reply. */
export function applyChatEvent(messages: ChatMessage[], event: ChatEvent): ChatMessage[] {
  switch (event.type) {
    case 'start': {
      const last = messages[messages.length - 1];
      const waiting = last?.role === 'assistant' && !last.content && !last.tool_calls?.length;
      return waiting ? messages : [...messages, { role: 'assistant', content: '' }];
    }
    case 'delta':
      return updateReply(messages, (reply) => ({ ...reply, content: reply.content + event.text }));
    case 'tool':
      return updateReply(messages, (reply) => ({
        ...reply,
        tool_calls: mergeCall(reply.tool_calls, event.call),
        // Once the call moves on, its question is settled.
        approvals: event.call.phase === 'start' ? reply.approvals : reply.approvals?.filter((request) => request.call_id !== event.call.call_id),
      }));
    case 'approval':
      return updateReply(messages, (reply) => ({ ...reply, approvals: [...(reply.approvals ?? []), event.request] }));
    case 'end':
      return closeApprovals(messages);
    default:
      return messages;
  }
}

/** Drops questions nobody can answer any more. */
export function closeApprovals(messages: ChatMessage[]): ChatMessage[] {
  return messages.map((message) => (message.approvals?.length ? { ...message, approvals: [] } : message));
}

export function dropApproval(messages: ChatMessage[], callId: string): ChatMessage[] {
  return messages.map((message) => (message.approvals ? { ...message, approvals: message.approvals.filter((request) => request.call_id !== callId) } : message));
}

const TOOL_NAMES: Record<string, string> = {
  list_local_tasks: 'Aufgaben ansehen',
  get_local_task: 'Aufgabe ansehen',
  create_local_task: 'Aufgabe anlegen',
  update_local_task: 'Aufgabe ändern',
  complete_local_task: 'Aufgabe abhaken',
  move_local_task: 'Aufgabe verschieben',
  reorder_local_task: 'Aufgabe umsortieren',
};

export function toolLabel(call: ToolCall): string {
  const name = TOOL_NAMES[call.tool_name] ?? call.tool_name.replace(/_/g, ' ');
  if (call.phase === 'start') return `${name} …`;
  if (call.phase === 'blocked') return `${name}: nicht ausgeführt`;
  if (call.phase === 'error') return `${name}: fehlgeschlagen`;
  return `${name}: fertig`;
}

export function formatArguments(request: ApprovalRequest): string {
  return typeof request.args === 'string' ? request.args : JSON.stringify(request.args ?? {}, null, 2);
}
