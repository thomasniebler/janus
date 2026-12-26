import { useState } from 'react';
import type { FormEvent } from 'react';
import type { TaskActions } from './TaskList';
import { addDays, dueLabel, findDay, formatDay, parseServerDate, toDueAt } from './dates';
import { URGENCY_LABELS } from './labels';
import { parseQuickTask } from './quickAdd';
import type { PlannerTask, TaskPatch, Urgency } from './types';

type Editor = 'day' | 'urgency' | 'step' | 'title';

const URGENCIES: Urgency[] = ['low', 'normal', 'high'];

export function TaskDetails({ task, today, onSave, onAddStep, onAsk }: TaskActions & { task: PlannerTask }) {
  const [editor, setEditor] = useState<Editor | null>(null);
  /** `null` until typed in, so changes from elsewhere show. */
  const [notes, setNotes] = useState<string | null>(null);
  const toggle = (next: Editor) => setEditor(editor === next ? null : next);

  async function save(patch: TaskPatch) {
    if (await onSave(task.id, patch)) setEditor(null);
  }

  async function saveNotes() {
    if (notes === null) return;
    const description = notes.trim() || null;
    if (description === task.description || await onSave(task.id, { description })) {
      // Keep what was typed while the save was running.
      setNotes((current) => (current === notes ? null : current));
    }
  }

  return (
    <div
      className="details"
      onKeyDown={(event) => {
        if (event.key !== 'Escape' || !editor) return;
        event.preventDefault();
        setEditor(null);
      }}
    >
      <textarea aria-label="Notizen" placeholder="Notiz dazu …" rows={1} value={notes ?? task.description ?? ''} onChange={(event) => setNotes(event.target.value)} onBlur={() => void saveNotes()} />
      <div className="chips">
        <button className="chip" aria-expanded={editor === 'day'} onClick={() => toggle('day')}>{task.due_at ? dueLabel(parseServerDate(task.due_at), today) : '+ Datum'}</button>
        <button className="chip" aria-expanded={editor === 'urgency'} onClick={() => toggle('urgency')}>{URGENCY_LABELS[task.urgency]}</button>
        <button className="chip" aria-expanded={editor === 'step'} onClick={() => toggle('step')}>+ Schritt</button>
        <button className="chip" aria-expanded={editor === 'title'} onClick={() => toggle('title')}>Umbenennen</button>
        <button className="chip ask" onClick={() => onAsk(`Hilf mir bei der Aufgabe „${task.title}“: `)}>Janus fragen</button>
      </div>
      {editor === 'day' && <DayEditor task={task} today={today} onSave={save} />}
      {editor === 'urgency' && (
        <div className="chips" role="group" aria-label="Dringlichkeit">
          {URGENCIES.map((urgency) => <button key={urgency} className="chip" aria-pressed={task.urgency === urgency} onClick={() => void save({ urgency })}>{URGENCY_LABELS[urgency]}</button>)}
        </div>
      )}
      {editor === 'step' && <LineEditor label="Neuer Schritt" action="Anlegen" onSubmit={(line) => onAddStep(parseQuickTask(line, today), task.id)} clears />}
      {editor === 'title' && <LineEditor label="Neuer Name" action="Speichern" initial={task.title} onSubmit={(title) => save({ title })} />}
    </div>
  );
}

function DayEditor({ task, today, onSave }: { task: PlannerTask; today: Date; onSave: (patch: TaskPatch) => Promise<void> }) {
  const [unknown, setUnknown] = useState(false);
  const saveDay = (day: Date) => onSave({ due_at: toDueAt(day, task.due_at) });
  return (
    <>
      <div className="chips">
        <button className="chip" onClick={() => void saveDay(today)}>Heute</button>
        <button className="chip" onClick={() => void saveDay(addDays(today, 1))}>Morgen</button>
        <button className="chip" onClick={() => void saveDay(addDays(today, 7))}>In einer Woche</button>
        {task.due_at && <button className="chip" onClick={() => void onSave({ due_at: null })}>Kein Datum</button>}
      </div>
      <LineEditor
        label="Anderer Tag"
        placeholder={`z. B. Freitag oder ${formatDay(addDays(today, 10), today, 'long')}`}
        action="Speichern"
        onSubmit={async (line) => {
          const found = findDay(line, today);
          setUnknown(!found);
          if (found) await saveDay(found.day);
        }}
      />
      {unknown && <p role="alert">Das Datum verstehe ich nicht. Schreib zum Beispiel „Freitag“, „in 3 Tagen“ oder „28.12.“.</p>}
    </>
  );
}

type LineEditorProps = {
  label: string;
  action: string;
  initial?: string;
  placeholder?: string;
  /** Empties the field after each entry, for adding several in a row. */
  clears?: boolean;
  onSubmit: (line: string) => Promise<unknown>;
};

function LineEditor({ label, action, initial = '', placeholder = label, clears = false, onSubmit }: LineEditorProps) {
  const [line, setLine] = useState(initial);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!line.trim()) return;
    const saved = await onSubmit(line.trim());
    if (clears && saved) setLine((current) => (current === line ? '' : current));
  }
  return (
    <form className="field" onSubmit={(event) => void submit(event)}>
      <input autoFocus aria-label={label} placeholder={placeholder} autoComplete="off" value={line} onChange={(event) => setLine(event.target.value)} />
      <button>{action}</button>
    </form>
  );
}
