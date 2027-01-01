import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { RefreshCw, Watch } from 'lucide-react';
import { coachesApi, type Coach, type CoachWatch as WatchState, type Sport } from '../../../lib/coachesApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { Button } from '../../ui/Button';
import { HelpTip } from '../../ui/HelpTip';
import { SyncProblem } from '../SyncProblem';
import type { CoachActions } from './coachQuestions';
import { dayLabel, sleepText } from './coachText';

interface CoachWatchProps {
  coach: Coach;
  watch: WatchState;
  actions: CoachActions;
}

const SPORTS: ReadonlyArray<readonly [Sport, string]> = [
  ['running', 'Running'],
  ['trail_running', 'Trail running'],
  ['walking', 'Walking and hiking'],
  ['cycling', 'Cycling'],
  ['swimming', 'Swimming'],
  ['strength', 'Strength training'],
  ['other', 'Everything else'],
];
const DEFAULT_SPORTS: Sport[] = ['running', 'trail_running'];

const WatchHelp: React.FC = () => (
  <HelpTip label="Polar">
    <p>After a run, sync your watch with Polar Flow. Within about ten minutes I know the minutes and the kilometres, your pulse and how you slept.</p>
    <p>I only see runs from after you connect. Disconnecting deletes what I read from Polar; the amounts already filled in stay.</p>
  </HelpTip>
);

/** Goes to Polar's consent screen; a watch that is connected for another coach is used at once. */
const ConnectButton: React.FC<CoachWatchProps & { label?: string; size?: 'sm' | 'lg' }> = ({ coach, watch, actions, label = 'Connect Polar', size }) => {
  const connect = useMutation({
    mutationFn: async () => (await coachesApi.polarAuthUrl(coach.id)).data.url,
    onSuccess: (url) => {
      window.location.href = url;
    },
  });
  const canReuse = watch.connected && !watch.sync_error && watch.state !== 'on';
  return (
    <>
      <Button
        size={size}
        icon={<Watch size={16} aria-hidden />}
        isLoading={connect.isPending}
        disabled={Boolean(actions.running)}
        onClick={() => (canReuse ? actions.run({ kind: 'watch', sports: DEFAULT_SPORTS }) : connect.mutate())}
      >
        {label}
      </Button>
      {connect.isError && (
        <p role="alert" className="w-full text-sm font-medium text-red-600 dark:text-red-400">
          {requestErrorMessage(connect.error, 'Could not open Polar.')}
        </p>
      )}
    </>
  );
};

/** Asked once, above the plan; "No" is remembered, and the settings still offer the watch. */
const WatchOffer: React.FC<CoachWatchProps> = (props) => (
  <section aria-label="Polar" className="space-y-3">
    <div className="flex items-center gap-1">
      <h3 className="text-lg font-bold">Do you run with a Polar watch?</h3>
      <WatchHelp />
    </div>
    <p className="text-sm">Then I fill in your minutes myself and only ask how it felt.</p>
    <div className="flex flex-wrap gap-2.5">
      <ConnectButton {...props} size="lg" />
      <Button size="lg" variant="ghost" disabled={Boolean(props.actions.running)} onClick={() => props.actions.run({ kind: 'watch', sports: [] })}>
        No
      </Button>
    </div>
  </section>
);

/** The way to a watch after a "No", and for coaches that are not asked. */
const WatchSetting: React.FC<CoachWatchProps> = (props) => (
  <div className="flex flex-wrap items-center gap-2.5 text-sm">
    <span>Take the amounts from a Polar watch</span>
    <WatchHelp />
    <ConnectButton {...props} size="sm" />
  </div>
);

const SportsForm: React.FC<{ watch: WatchState; actions: CoachActions; onDone: () => void }> = ({ watch, actions, onDone }) => {
  const [sports, setSports] = useState<Sport[]>(watch.sports);
  const toggle = (sport: Sport, isOn: boolean) => setSports(isOn ? [...sports, sport] : sports.filter((entry) => entry !== sport));
  return (
    <fieldset className="space-y-1">
      <legend className="font-semibold">What counts?</legend>
      {SPORTS.map(([sport, label]) => (
        <label key={sport} className="flex min-h-11 items-center gap-3">
          <input type="checkbox" className="size-5" checked={sports.includes(sport)} onChange={(event) => toggle(sport, event.target.checked)} />
          {label}
        </label>
      ))}
      <div className="flex flex-wrap gap-2 pt-1">
        <Button
          size="sm"
          disabled={sports.length === 0}
          isLoading={actions.running?.kind === 'watch'}
          onClick={() => actions.run({ kind: 'watch', sports }, { onSuccess: onDone })}
        >
          Save sports
        </Button>
        <Button size="sm" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </fieldset>
  );
};

const lastRun = (coach: Coach, watch: WatchState): string => {
  if (!watch.last_run_day) return 'No run taken over yet.';
  return `Last run: ${watch.last_run_day === coach.today ? 'today' : dayLabel(watch.last_run_day)}, ${watch.last_run_time}.`;
};

/** A connected watch: what came last, what counts, and the way out. */
const WatchSection: React.FC<CoachWatchProps> = ({ coach, watch, actions }) => {
  const [isChoosing, setIsChoosing] = useState(false);
  const isBusy = Boolean(actions.running);
  const labels = SPORTS.filter(([sport]) => watch.sports.includes(sport)).map(([, label]) => label);
  return (
    <section aria-label="Polar" className="space-y-1 text-sm">
      <div className="flex items-center gap-1">
        <h3 className="text-base font-bold">Polar</h3>
        <WatchHelp />
      </div>
      {watch.sync_error ? <SyncProblem message={watch.sync_error} /> : <p>Connected. {lastRun(coach, watch)}</p>}
      {watch.sleep && <p>Sleep this week: {sleepText(watch.sleep)}</p>}
      {isChoosing ? (
        <SportsForm watch={watch} actions={actions} onDone={() => setIsChoosing(false)} />
      ) : (
        <>
          <p className="text-gray-500 dark:text-gray-400">Counts: {labels.join(', ')}</p>
          <div className="flex flex-wrap items-center gap-2">
            {watch.sync_error && <ConnectButton coach={coach} watch={watch} actions={actions} label="Connect again" size="sm" />}
            {/* With a sheet, its "Read again" reads the watch too. */}
            {coach.source === 'weekly' && (
              <Button
                size="sm"
                variant="ghost"
                icon={<RefreshCw size={14} aria-hidden />}
                isLoading={actions.running?.kind === 'refresh'}
                disabled={isBusy}
                onClick={() => actions.run({ kind: 'refresh' })}
              >
                Read now
              </Button>
            )}
            <Button size="sm" variant="ghost" disabled={isBusy} onClick={() => setIsChoosing(true)}>
              Change sports
            </Button>
            <Button size="sm" variant="ghost" disabled={isBusy} onClick={() => actions.run({ kind: 'watch', sports: [] })}>
              Disconnect
            </Button>
          </div>
        </>
      )}
    </section>
  );
};

const PARTS: Record<WatchState['state'], React.FC<CoachWatchProps>> = { offer: WatchOffer, off: WatchSetting, on: WatchSection };

/** The watch where the card has room for this `state`; nothing in any other state. A paused coach offers nothing. */
export const WatchPart: React.FC<{ coach: Coach; state: WatchState['state']; actions: CoachActions }> = ({ coach, state, actions }) => {
  if (coach.watch?.state !== state || (state === 'offer' && coach.status === 'paused')) return null;
  const Part = PARTS[state];
  return <Part coach={coach} watch={coach.watch} actions={actions} />;
};
