import React from 'react';
import { Lightbulb } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { skillApi } from '../../api';
import { formatServerDateTime } from '../../lib/serverTime';
import { skillSuggestionsApi, type SkillSuggestion } from '../../skillSuggestionsApi';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { HelpTip } from '../ui/HelpTip';
import { suggestionCountsQueryKey } from './suggestionCounts';

const MUTED = 'text-gray-600 dark:text-gray-300 uiv2:text-v2-text-muted uiv5:text-v5-muted';

const SKILL_KEYS = [['skills'], ['skill-suggestions'], suggestionCountsQueryKey];

/** When Janus suggests a skill. Shown also while nothing is suggested, so it can be switched on again. */
export const SkillSuggestionThreshold: React.FC = () => {
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: ['skill-suggestions', 'settings'],
    queryFn: async () => (await skillSuggestionsApi.getMinChats()).data.min_chats,
  });
  const save = useMutation({
    mutationFn: (minChats: number) => skillSuggestionsApi.setMinChats(minChats),
    onSettled: () => Promise.all(SKILL_KEYS.map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
  if (data === undefined) return null;
  return (
    <div className={`flex flex-wrap items-center gap-2 text-sm ${MUTED}`}>
      <label htmlFor="skill-suggestion-threshold">Suggest a skill when I ask for the same thing in</label>
      <select
        id="skill-suggestion-threshold"
        value={save.isPending ? save.variables : data}
        disabled={save.isPending}
        onChange={(event) => save.mutate(Number(event.target.value))}
        className="min-h-9 rounded-lg border border-gray-500/40 bg-transparent px-2 text-sm uiv2:rounded-none uiv5:rounded-none"
      >
        <option value={3}>3 chats</option>
        <option value={5}>5 chats</option>
        <option value={10}>10 chats</option>
        <option value={0}>Never</option>
      </select>
      <HelpTip label="Skill suggestions">
        Janus looks at your chats of the last 30 days every night. Each day in the main chat counts as one chat.
      </HelpTip>
      {save.isError ? (
        <span role="alert" className="text-red-600 dark:text-red-400">
          Not saved. Please try again.
        </span>
      ) : null}
    </div>
  );
};

const SuggestedSkill: React.FC<{ suggestion: SkillSuggestion; onChange: (suggestion: SkillSuggestion) => void }> = ({
  suggestion,
  onChange,
}) => {
  const queryClient = useQueryClient();
  const refresh = () => Promise.all(SKILL_KEYS.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
  const save = useMutation({
    mutationFn: () => {
      const skill = {
        name: suggestion.name,
        description: suggestion.description,
        content: suggestion.content,
        suggestion_id: suggestion.id,
      };
      return suggestion.extends_skill_id === null ? skillApi.createSkill(skill) : skillApi.updateSkill(suggestion.extends_skill_id, skill);
    },
    onSuccess: refresh,
  });
  const dismiss = useMutation({ mutationFn: () => skillSuggestionsApi.dismiss(suggestion.id), onSuccess: refresh });
  const busy = save.isPending || dismiss.isPending;
  return (
    <li data-testid="skill-suggestion" className="space-y-3 border-t border-gray-500/20 pt-3 first:border-t-0 first:pt-0">
      <div className="space-y-1">
        <p className="text-base font-semibold">{suggestion.goal}</p>
        <p className={`text-xs ${MUTED}`}>
          You asked for this in {suggestion.chats} chats, last on{' '}
          {formatServerDateTime(suggestion.last_asked_at, { day: 'numeric', month: 'short' })}.
          {suggestion.extends_skill_id === null ? '' : ` Changes your skill ${suggestion.name}.`}
        </p>
      </div>
      <div className="space-y-1">
        <p className="text-sm font-medium">What Janus would do from now on</p>
        <ul className={`list-disc space-y-1 pl-5 text-sm ${MUTED}`}>
          {suggestion.summary.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </div>
      <details className="text-sm">
        <summary className="inline-flex min-h-8 cursor-pointer items-center underline underline-offset-4">Read the whole skill</summary>
        <p className={`my-2 ${MUTED}`}>{suggestion.description}</p>
        <article className="prose prose-sm dark:prose-invert max-w-none">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{suggestion.content}</ReactMarkdown>
        </article>
      </details>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" isLoading={save.isPending} disabled={busy} onClick={() => save.mutate()}>
          Save skill
        </Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={() => onChange(suggestion)}>
          Change it
        </Button>
        <Button size="sm" variant="ghost" isLoading={dismiss.isPending} disabled={busy} onClick={() => dismiss.mutate()}>
          Not useful
        </Button>
      </div>
      {save.isError || dismiss.isError ? (
        <p role="alert" className="text-xs text-red-600 dark:text-red-400">
          That did not work. Please try again.
        </p>
      ) : null}
    </li>
  );
};

/**
 * Skills Janus wrote for what the user keeps asking for, found by the nightly memory review. Each says what it is
 * for and what would change; saving takes one press, and `onChange` opens the editor with the skill filled in.
 */
export const SkillSuggestions: React.FC<{ onChange: (suggestion: SkillSuggestion) => void }> = ({ onChange }) => {
  const { data } = useQuery({
    queryKey: ['skill-suggestions', 'list'],
    queryFn: async () => (await skillSuggestionsApi.list()).data,
  });
  if (!data || data.length === 0) return null;
  return (
    <Card className="space-y-3 p-4" data-testid="skill-suggestions">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        <Lightbulb size={16} className="text-primary" aria-hidden="true" />
        {data.length === 1 ? 'Suggested skill' : 'Suggested skills'}
      </h3>
      <ul className="space-y-3">
        {data.map((suggestion) => (
          <SuggestedSkill key={suggestion.id} suggestion={suggestion} onChange={onChange} />
        ))}
      </ul>
    </Card>
  );
};
