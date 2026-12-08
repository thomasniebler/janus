import React from 'react';
import { AudioLines, Hand, Mic, MicOff, Pause, X } from 'lucide-react';

import type { TalkMode, TalkState } from '../../hooks/useTalkMode';
import { Button } from '../ui/Button';

const STATE_LABELS: Record<TalkState, string> = {
  off: '',
  listening: 'Listening…',
  thinking: 'Thinking…',
  speaking: 'Speaking…',
  paused: 'Paused',
  error: 'Talk mode stopped',
};

const ORB_STYLES: Record<TalkState, string> = {
  off: '',
  listening: 'bg-primary/15 text-primary ring-4 ring-primary/25 animate-pulse',
  thinking: 'bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-300 animate-pulse',
  speaking: 'bg-primary text-white ring-4 ring-primary/30',
  paused: 'bg-gray-100 text-gray-400 dark:bg-gray-800',
  error: 'bg-red-50 text-red-500 dark:bg-red-900/30 dark:text-red-300',
};

export interface TalkModePanelProps {
  talk: Pick<TalkMode, 'state' | 'interim' | 'error' | 'privacyNote' | 'start' | 'interrupt' | 'pause' | 'end'>;
  characterName: string;
  /** What Janus is doing while it thinks (the same line the input shows). */
  activity: string | null;
}

const OrbIcon: React.FC<{ state: TalkState }> = ({ state }) => {
  if (state === 'speaking') return <AudioLines size={28} />;
  if (state === 'paused' || state === 'error') return <MicOff size={28} />;
  return <Mic size={28} />;
};

/**
 * Talk mode, in place of the chat input: Janus listens, answers aloud, and listens
 * again. The transcript above keeps showing both sides as text.
 */
export const TalkModePanel: React.FC<TalkModePanelProps> = ({ talk, characterName, activity }) => {
  const { state } = talk;
  const label = state === 'speaking' ? `${characterName} is speaking…` : STATE_LABELS[state];
  const detail = talk.error ?? (state === 'listening' ? talk.interim : state === 'thinking' ? activity : null);
  // Tapping the orb is the one obvious action of each state.
  const orbAction =
    state === 'listening'
      ? { run: talk.pause, label: 'Pause listening' }
      : state === 'thinking' || state === 'speaking'
        ? { run: talk.interrupt, label: `Interrupt ${characterName}` }
        : { run: talk.start, label: 'Start talking' };

  return (
    <section
      aria-label="Talk mode"
      className="flex flex-col items-center gap-3 border-t border-gray-100 bg-gray-50/50 p-4 text-center dark:border-gray-800 dark:bg-gray-800/50"
    >
      <button
        type="button"
        onClick={orbAction.run}
        aria-label={orbAction.label}
        title={orbAction.label}
        className={`flex h-16 w-16 items-center justify-center rounded-full transition-all ${ORB_STYLES[state]}`}
      >
        <OrbIcon state={state} />
      </button>
      <div role="status" aria-live="polite" className="min-h-[2.5rem] space-y-0.5">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-200">{label}</p>
        {detail && (
          <p className={`text-xs ${talk.error ? 'text-red-600 dark:text-red-300' : 'text-gray-500 dark:text-gray-400'}`}>
            {detail}
          </p>
        )}
      </div>
      <div className="flex flex-wrap justify-center gap-2">
        {(state === 'thinking' || state === 'speaking') && (
          <Button type="button" variant="outline" size="sm" onClick={talk.interrupt} icon={<Hand size={14} />}>
            Interrupt
          </Button>
        )}
        {state === 'listening' && (
          <Button type="button" variant="outline" size="sm" onClick={talk.pause} icon={<Pause size={14} />}>
            Pause
          </Button>
        )}
        {(state === 'paused' || state === 'error') && (
          <Button type="button" variant="outline" size="sm" onClick={talk.start} icon={<Mic size={14} />}>
            Talk
          </Button>
        )}
        <Button type="button" variant="ghost" size="sm" onClick={talk.end} icon={<X size={14} />}>
          End talk mode
        </Button>
      </div>
      <p className="max-w-sm text-[11px] leading-snug text-gray-400 dark:text-gray-500">{talk.privacyNote}</p>
    </section>
  );
};
