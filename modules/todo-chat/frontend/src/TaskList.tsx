import { useState } from 'react';
import { TaskDetails } from './TaskDetails';
import { daysUntil, formatDay, parseServerDate } from './dates';
import type { QuickTask } from './quickAdd';
import { groupTasks, isDone, isFinished, isUrgent, sortSteps } from './taskTree';
import type { PlannerTask, TaskPatch } from './types';

export type TaskActions = {
  today: Date;
  openId: number | null;
  onOpen: (id: number | null) => void;
  onToggle: (task: PlannerTask) => Promise<void>;
  onSave: (id: number, patch: TaskPatch) => Promise<boolean>;
  onAddStep: (task: QuickTask, parentId: number) => Promise<boolean>;
  onAsk: (text: string) => void;
};

export function TaskList({ tasks, ...actions }: TaskActions & { tasks: PlannerTask[] }) {
  const [showDone, setShowDone] = useState(false);
  const finished = tasks.filter(isFinished).length;
  const groups = groupTasks(showDone ? tasks : tasks.filter((task) => !isFinished(task)), actions.today);
  return (
    <div className="tasks">
      {groups.map((group) => (
        <section key={group.name}>
          <h2>{group.name}</h2>
          <ul>{group.tasks.map((task) => <TaskItem key={task.id} task={task} {...actions} />)}</ul>
        </section>
      ))}
      {finished === tasks.length && (
        <div className="empty">
          <p>Hier ist gerade nichts zu tun. Schreib oben eine Aufgabe auf oder plan mit mir.</p>
          <button className="chip ask" onClick={() => actions.onAsk('Hilf mir, meine nächste Aufgabe zu planen.')}>Mit Janus planen</button>
        </div>
      )}
      {finished > 0 && <button className="show-done" aria-expanded={showDone} onClick={() => setShowDone(!showDone)}>{showDone ? 'Erledigte ausblenden' : `Erledigte zeigen (${finished})`}</button>}
    </div>
  );
}

function TaskItem({ task, ...actions }: TaskActions & { task: PlannerTask }) {
  const { today, openId, onOpen, onToggle } = actions;
  const done = isDone(task);
  const due = task.due_at ? parseServerDate(task.due_at) : null;
  const steps = sortSteps(task.children ?? []);
  const open = openId === task.id;
  const meta = [
    task.status === 'In Progress' && 'in Arbeit',
    steps.length > 0 && `${steps.filter(isDone).length} von ${steps.length}`,
    due && formatDay(due, today),
  ].filter(Boolean).join(' · ');
  return (
    <li>
      <div className={`task ${done ? 'done' : tone(task, due, today)}`}>
        <div className="task-row">
          <button className="check" aria-label={done ? `„${task.title}“ wieder öffnen` : `„${task.title}“ abhaken`} onClick={() => void onToggle(task)}>
            <span>{done ? '✓' : isUrgent(task) && '!'}</span>
          </button>
          <button className="task-title" aria-expanded={open} onClick={() => onOpen(open ? null : task.id)}>
            <span>{task.title}</span>
            {meta && <small>{meta}</small>}
          </button>
        </div>
        {open && <TaskDetails task={task} {...actions} />}
      </div>
      {steps.length > 0 && <ul>{steps.map((step) => <TaskItem key={step.id} task={step} {...actions} />)}</ul>}
    </li>
  );
}

function tone(task: PlannerTask, due: Date | null, today: Date) {
  const days = due && daysUntil(due, today);
  if (days !== null && days < 0) return 'pressing';
  if (days === 0 || days === 1) return 'soon';
  if (isUrgent(task)) return 'pressing';
  return due ? 'dated' : '';
}
