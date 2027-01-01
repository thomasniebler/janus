import React from 'react';
import { Lightbulb } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { skillSuggestionsApi, type SkillSuggestion } from '../../skillSuggestionsApi';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { HelpTip } from '../ui/HelpTip';
import { suggestionCountsQueryKey } from './suggestionCounts';

/** The routine's tools in order; steps that only sometimes belong to it are shown in parentheses. */
const Chain: React.FC<{ suggestion: SkillSuggestion }> = ({ suggestion }) => (
  <p className="font-mono text-xs text-gray-500 dark:text-gray-400">
    {suggestion.tools.map((tool, index) => (suggestion.optional[index] ? `(${tool})` : tool)).join(' → ')}
  </p>
);

/**
 * Routines Janus noticed in your chats (the same tools in the same order, in five chats or more), offered as
 * skills to write (JAN-407). Each one says what it is for: a model-written goal once available, and what you
 * asked in those chats. A routine that grows an existing skill is offered as an extension of that skill.
 * Drafting only prefills the skill designer; nothing is saved until you save it.
 */
export const SkillSuggestions: React.FC<{
  /** ``tools`` is the routine, recorded on the skill when it is saved. */
  onDraft: (brief: string, tools: string[]) => void;
  onExtend: (skillId: number, brief: string, tools: string[]) => void;
}> = ({ onDraft, onExtend }) => {
  const queryClient = useQueryClient();
  const { data } = useQuery({ queryKey: ['skill-suggestions'], queryFn: async () => (await skillSuggestionsApi.list()).data });
  const missing = (data ?? []).filter((suggestion) => !suggestion.intent).map((suggestion) => suggestion.key);
  // One model call for the goals still missing; keyed by them, so a failed call is not repeated for the same set.
  useQuery({
    queryKey: ['skill-suggestion-intents', missing.join(',')],
    queryFn: async () => {
      const intents = (await skillSuggestionsApi.intents()).data.intents;
      if (missing.some((key) => intents[key])) await queryClient.invalidateQueries({ queryKey: ['skill-suggestions'] });
      return intents;
    },
    enabled: missing.length > 0,
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const dismiss = useMutation({
    mutationFn: (key: string) => skillSuggestionsApi.dismiss(key),
    onSuccess: () =>
      Promise.all([['skill-suggestions'], suggestionCountsQueryKey].map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
  if (!data || data.length === 0) return null;
  return (
    <Card className="space-y-3 p-4" data-testid="skill-suggestions">
      <div className="flex items-center gap-2">
        <Lightbulb size={16} className="text-primary" />
        <h3 className="text-sm font-semibold">Suggested skills</h3>
        <HelpTip label="Suggested skills">Things Janus did the same way in several recent chats. A skill makes them reliable.</HelpTip>
      </div>
      <ul className="space-y-2">
        {data.map((suggestion: SkillSuggestion) => (
          <li
            key={suggestion.key}
            data-testid="skill-suggestion"
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/10 p-3"
          >
            <div className="min-w-0 space-y-1">
              {suggestion.intent ? <p className="text-sm font-medium">{suggestion.intent}</p> : null}
              {suggestion.requests.length > 0 ? (
                <p className="text-xs text-gray-600 dark:text-gray-300">
                  You asked: {suggestion.requests.map((request) => `“${request}”`).join(', ')}
                </p>
              ) : null}
              <Chain suggestion={suggestion} />
              <p className="text-xs text-gray-500 dark:text-gray-400">
                In {suggestion.chats} chats{suggestion.examples.length > 0 ? `, e.g. ${suggestion.examples.join(', ')}` : ''}
                {suggestion.extends ? ` · extends the skill ${suggestion.extends.name}` : ''}
              </p>
            </div>
            <div className="flex gap-2">
              {suggestion.extends ? (
                <Button size="sm" onClick={() => suggestion.extends && onExtend(suggestion.extends.id, suggestion.brief, suggestion.tools)}>
                  Extend {suggestion.extends.name}
                </Button>
              ) : (
                <Button size="sm" onClick={() => onDraft(suggestion.brief, suggestion.tools)}>Draft skill</Button>
              )}
              <Button size="sm" variant="ghost" isLoading={dismiss.isPending && dismiss.variables === suggestion.key} onClick={() => dismiss.mutate(suggestion.key)}>
                Not now
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
};
