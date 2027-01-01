import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { coachesApi, type Coach, type CoachOverview, type CoachUpdate, type DayReport, type Sport } from '../../../lib/coachesApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { waitingQueryKey } from '../../../lib/waitingApi';

/** Kept apart from the page, like the other counts: every shell imports it for the Coaches badge. */
export const coachesQueryKey = ['coaches'] as const;

export const useCoaches = () =>
  useQuery({
    queryKey: coachesQueryKey,
    queryFn: async () => (await coachesApi.list()).data,
    refetchInterval: 60000,
  });

/** The active coaches that wait for an answer. */
export const withQuestion = (overview: CoachOverview | undefined): Coach[] =>
  (overview?.coaches ?? []).filter((coach) => coach.question !== null);

export const useOpenCoachQuestionCount = (): number => withQuestion(useCoaches().data).length;

export const coachQuestionBadgeLabel = (count: number): string => `${count} question${count === 1 ? '' : 's'} from your coaches`;

export type CoachAction =
  | { kind: 'report'; day: string; report: DayReport }
  | { kind: 'skip' }
  | { kind: 'hold'; gone: boolean; fullPlan: boolean }
  | { kind: 'undo'; changeId: number }
  | { kind: 'apply'; reviewId: number }
  | { kind: 'update'; values: CoachUpdate }
  | { kind: 'refresh' }
  | { kind: 'refuse'; day: string }
  | { kind: 'watch'; sports: Sport[] };

const send = (id: number, action: CoachAction) => {
  switch (action.kind) {
    case 'report':
      return coachesApi.report(id, action.day, action.report);
    case 'skip':
      return coachesApi.skip(id);
    case 'hold':
      return coachesApi.answerHold(id, action.gone, action.fullPlan);
    case 'undo':
      return coachesApi.undo(id, action.changeId);
    case 'apply':
      return coachesApi.applyReview(id, action.reviewId);
    case 'update':
      return coachesApi.update(id, action.values);
    case 'refresh':
      return coachesApi.refresh(id);
    case 'refuse':
      return coachesApi.refuseRun(id, action.day);
    case 'watch':
      return coachesApi.chooseWatch(id, action.sports);
  }
};

/** One coach's buttons. The answer of every change replaces the coach in the list, so nothing is fetched twice. */
export const useCoachActions = (coachId: number) => {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: async (action: CoachAction) => (await send(coachId, action)).data,
    onSuccess: (coach) => {
      queryClient.setQueryData<CoachOverview>(coachesQueryKey, (overview) =>
        overview && { ...overview, coaches: overview.coaches.map((entry) => (entry.id === coach.id ? coach : entry)) }
      );
      void queryClient.invalidateQueries({ queryKey: waitingQueryKey });
    },
  });
  return {
    run: mutation.mutate,
    running: mutation.isPending ? mutation.variables : undefined,
    done: mutation.isSuccess ? mutation.variables : undefined,
    error: mutation.isError ? requestErrorMessage(mutation.error, 'That did not work. Please try again.') : null,
  };
};

export type CoachActions = ReturnType<typeof useCoachActions>;
