import { dueLabel, parseServerDate } from './dates';
import { STATUS_LABELS, URGENCY_LABELS } from './labels';
import { findTask } from './taskTree';
import type { ApprovalRequest, PlannerTask, Urgency } from './types';

export type ApprovalText = {
  question: string;
  yes: string;
  /** What is about to change, or `null` when only the raw details can say it. */
  subject: string | null;
  changes: string[];
};

const QUESTIONS: Record<string, [question: string, yes: string]> = {
  create_local_task: ['Darf ich das anlegen?', 'Ja, anlegen'],
  update_local_task: ['Darf ich das ändern?', 'Ja, ändern'],
  move_local_task: ['Darf ich das verschieben?', 'Ja, verschieben'],
  reorder_local_task: ['Darf ich das umsortieren?', 'Ja, umsortieren'],
  complete_local_task: ['Darf ich das abhaken?', 'Ja, abhaken'],
};

/** Puts a request into words. Whatever it can't word completely keeps its raw details. */
export function describeApproval(request: ApprovalRequest, tasks: PlannerTask[], today: Date): ApprovalText {
  const [question, yes] = QUESTIONS[request.tool_name] ?? ['Darf ich das tun?', 'Ja, erlauben'];
  const raw: ApprovalText = { question, yes, subject: null, changes: [] };
  if (!QUESTIONS[request.tool_name] || request.args_truncated || typeof request.args !== 'object' || request.args === null) return raw;

  const { task_id: taskId, ...values } = request.args as Record<string, unknown>;
  const creates = request.tool_name === 'create_local_task';
  const task = creates ? null : findTask(tasks, Number(taskId));
  if (!creates && !task) return raw;
  const subject = creates ? String(values.title) : (task as PlannerTask).title;
  if (creates) delete values.title;

  const changes: string[] = [];
  // Moving without a parent puts the task at the top level; elsewhere null means unchanged.
  if (request.tool_name === 'move_local_task' && values.parent_task_id == null) changes.push('auf die oberste Ebene');
  for (const [key, value] of Object.entries(values)) {
    if (value === null || value === undefined) continue;
    const text = describeChange(key, value, task, tasks, today);
    if (text === null) return raw;
    changes.push(text);
  }
  return { question, yes, subject, changes };
}

function describeChange(key: string, value: unknown, task: PlannerTask | null, tasks: PlannerTask[], today: Date): string | null {
  switch (key) {
    case 'title':
      return `neuer Name: „${String(value)}“`;
    case 'description':
      return `${task?.description ? 'neue Notiz (ersetzt die alte)' : 'Notiz'}: ${String(value)}`;
    case 'urgency': {
      const label = (urgency: Urgency) => URGENCY_LABELS[urgency]?.toLowerCase() ?? String(urgency);
      return `Dringlichkeit ${label(value as Urgency)}${task ? ` statt ${label(task.urgency)}` : ''}`;
    }
    case 'status': {
      const label = (status: unknown) => STATUS_LABELS[String(status)] ?? String(status);
      return `Status ${label(value)}${task ? ` statt ${label(task.status)}` : ''}`;
    }
    case 'due_at': {
      const due = parseServerDate(String(value));
      if (Number.isNaN(due.getTime())) return `fällig: ${String(value)}`;
      return `fällig am ${dueLabel(due, today)}${task?.due_at ? ` statt am ${dueLabel(parseServerDate(task.due_at), today)}` : ''}`;
    }
    case 'parent_task_id': {
      const parent = findTask(tasks, Number(value));
      return parent && `als Schritt von „${parent.title}“`;
    }
    case 'sort_order':
      return `Platz ${String(value)} in der Reihenfolge`;
    default:
      return null;
  }
}
