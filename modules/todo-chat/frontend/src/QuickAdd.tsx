import { useState } from 'react';
import type { FormEvent } from 'react';
import { formatDay } from './dates';
import { URGENCY_LABELS } from './labels';
import { parseQuickTask } from './quickAdd';
import type { QuickTask } from './quickAdd';

type QuickAddProps = { today: Date; onAdd: (task: QuickTask) => Promise<boolean> };

export function QuickAdd({ today, onAdd }: QuickAddProps) {
  const [line, setLine] = useState('');
  const [readsDay, setReadsDay] = useState(true);
  const [busy, setBusy] = useState(false);
  const task = parseQuickTask(line, today, readsDay);

  function change(text: string) {
    setLine(text);
    if (!text) setReadsDay(true);
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!task.title || busy) return;
    setBusy(true);
    if (await onAdd(task)) {
      // Keep what was typed while the task was being added.
      setLine((current) => (current === line ? '' : current));
      setReadsDay(true);
    }
    setBusy(false);
  }

  return (
    <form className="quick-add" onSubmit={(event) => void add(event)}>
      <div className="field">
        <input id="quick-add" aria-label="Neue Aufgabe" autoComplete="off" placeholder="Neue Aufgabe, z. B. Zahnarzt morgen !hoch" value={line} onChange={(event) => change(event.target.value)} />
        <button aria-label="Aufgabe anlegen">+</button>
      </div>
      {(task.day || task.urgency !== 'normal') && (
        <p className="understood">
          {task.day && <button type="button" className="chip" aria-label="Kein Datum, Text behalten" onClick={() => setReadsDay(false)}>{formatDay(task.day, today, 'long')} ×</button>}
          {task.urgency !== 'normal' && <span className="chip">{URGENCY_LABELS[task.urgency]}</span>}
        </p>
      )}
    </form>
  );
}
