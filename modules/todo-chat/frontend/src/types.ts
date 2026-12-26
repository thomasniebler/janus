export type TaskStatus = 'Todo' | 'In Progress' | 'Done';
export type Urgency = 'low' | 'normal' | 'high' | 'critical';

export type PlannerTask = {
  id: number;
  title: string;
  description: string | null;
  status: TaskStatus;
  urgency: Urgency;
  priority: string | null;
  due_at: string | null;
  scheduled_for: string | null;
  completed_at: string | null;
  parent_task_id: number | null;
  sort_order: number | null;
  child_count: number;
  open_child_count: number;
  read_only: boolean;
  source: string;
  children?: PlannerTask[];
};

export type ConnectionSettings = {
  base_url: string;
  conversation_id: number | null;
  connected: boolean;
  username: string | null;
  /** How long the login lasts; `null` while logged out. */
  storage: 'persistent' | 'until_reboot' | 'unsaved' | null;
  /** Why Janus could not check the saved login; asking again checks it again. */
  unreachable: string | null;
};

export type Conversation = { id: number; title: string | null };

export type ToolCall = {
  call_id: string;
  tool_name: string;
  phase: 'start' | 'end' | 'error' | 'blocked';
};

export type ApprovalRequest = {
  call_id: string;
  tool_name: string;
  display_name: string;
  reason: string;
  args: unknown;
  args_truncated: boolean;
};

export type ApprovalDecision = 'approve' | 'always' | 'deny';

export type ChatMessage = {
  role: 'user' | 'assistant';
  content: string;
  tool_calls?: ToolCall[];
  approvals?: ApprovalRequest[];
};

/** What the desktop shell reports while a reply arrives (`ChatEvent` in `chat.rs`). */
export type ChatEvent =
  | { type: 'conversation'; id: number }
  | { type: 'start' }
  | { type: 'delta'; text: string }
  | { type: 'tool'; call: ToolCall }
  | { type: 'approval'; request: ApprovalRequest }
  | { type: 'stopped' }
  | { type: 'end' };

/** What the desktop shell reports about other clients (`Change` in `changes.rs`). */
export type DomainChange = { type: 'live' } | { type: 'offline' } | { type: 'changed'; domains: string[] };

export type TaskPatch = {
  title?: string;
  description?: string | null;
  status?: TaskStatus;
  urgency?: Urgency;
  due_at?: string | null;
  parent_task_id?: number | null;
  sort_order?: number | null;
};
