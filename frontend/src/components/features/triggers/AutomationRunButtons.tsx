import React from 'react';
import { FlaskConical, Play } from 'lucide-react';
import { Button } from '../../ui/Button';

interface AutomationRunButtonsProps {
  /** Built-in automations prepare and deliver around the model, so they cannot be tried. */
  isBuiltin: boolean;
  running: boolean;
  trying: boolean;
  onRun: () => void;
  onTry: () => void;
}

/**
 * Run now, and Try it: a trial in which tools that read run and every other tool only records what it would
 * have done.
 */
export const AutomationRunButtons: React.FC<AutomationRunButtonsProps> = ({ isBuiltin, running, trying, onRun, onTry }) => (
  <>
    <Button size="sm" variant="outline" icon={<Play size={14} />} isLoading={running} onClick={onRun}>
      Run now
    </Button>
    {!isBuiltin && (
      <Button
        size="sm"
        variant="outline"
        icon={<FlaskConical size={14} />}
        title="Runs once without changing anything: tools that read work, every other tool only records what it would have done."
        isLoading={trying}
        onClick={onTry}
      >
        Try it
      </Button>
    )}
  </>
);
