import React, { useState } from 'react';

import type { TaskBackendOption } from '../../../lib/taskBackendsApi';
import { Button } from '../../ui/Button';
import { Modal } from '../../ui/Modal';

interface MoveTasksDialogProps {
  target: TaskBackendOption;
  /** The other places with open tasks. */
  origins: TaskBackendOption[];
  /** The target is chosen already; only tasks left behind are moved. */
  isChosen: boolean;
  isPending: boolean;
  onChoose: (choice: { move: boolean; delete_originals: boolean }) => void;
  onCancel: () => void;
}

/** Offers to take the open tasks along to the place the user picked. */
export const MoveTasksDialog: React.FC<MoveTasksDialogProps> = ({ target, origins, isChosen, isPending, onChoose, onCancel }) => {
  const [deletesOriginals, setDeletesOriginals] = useState(false);
  const count = origins.reduce((total, origin) => total + origin.open_tasks, 0);
  const tasks = count === 1 ? '1 task' : `${count} tasks`;
  const services = origins.filter((origin) => origin.id !== 'local' && origin.access === 'write').map((origin) => origin.label);
  return (
    <Modal isOpen onClose={onCancel} title={`Move your tasks to ${target.label}?`}>
      <div className="space-y-4 text-sm">
        <ul className="space-y-1">
          {origins.map((origin) => (
            <li key={origin.id}>
              <strong>{origin.open_tasks}</strong> open in {origin.label}
              {origin.account && ` (${origin.account})`}
            </li>
          ))}
        </ul>
        {!isChosen && <p>Tasks you do not move stay where they are, and Janus no longer shows them.</p>}
        {services.length > 0 && (
          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              checked={deletesOriginals}
              onChange={(event) => setDeletesOriginals(event.target.checked)}
              className="mt-0.5 h-4 w-4 shrink-0 accent-primary"
            />
            <span>Then delete them in {services.join(' and ')}. Each one goes only once its copy is saved.</span>
          </label>
        )}
        <div className="flex flex-col gap-2">
          <Button isLoading={isPending} onClick={() => onChoose({ move: true, delete_originals: deletesOriginals })}>
            Move {tasks}
          </Button>
          {!isChosen && (
            <Button variant="secondary" disabled={isPending} onClick={() => onChoose({ move: false, delete_originals: false })}>
              Switch without moving
            </Button>
          )}
          <Button variant="ghost" disabled={isPending} onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </div>
    </Modal>
  );
};
