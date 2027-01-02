import React, { useState } from 'react';
import { LayoutTemplate } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { automationTemplatesApi, automationTemplatesQueryKey, type AutomationTemplate } from '../../../automationTemplatesApi';
import { Button } from '../../ui/Button';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { triggerProposalQueryKey } from './triggerProposalCount';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const when = (template: AutomationTemplate): string => {
  if (template.kind === 'event') return 'Runs when a new calendar event appears';
  const schedule = template.schedule as { time?: string; days?: number[] } | null | undefined;
  if (!schedule?.time) return 'Runs on a schedule';
  const days = schedule.days && schedule.days.length > 0 && schedule.days.length < 7 ? schedule.days.map((day) => WEEKDAYS[day]).join(', ') : 'every day';
  return `Runs at ${schedule.time} (${days})`;
};

const refusal = (error: unknown): string => {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === 'string' ? detail : 'The template could not be used.';
};

const TemplateRow: React.FC<{ template: AutomationTemplate }> = ({ template }) => {
  const queryClient = useQueryClient();
  const use = useMutation({
    mutationFn: () => automationTemplatesApi.use(template.id),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: triggerProposalQueryKey }); // the templates are under this key
    },
  });
  const needsOk = template.tools.filter((tool) => !tool.allowed);
  return (
    <li className="space-y-2 rounded-lg border border-gray-200 p-3 dark:border-gray-700" data-testid={`automation-template-${template.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h4 className="font-semibold">{template.name}</h4>
          <p className="text-xs text-gray-500">{when(template)}</p>
        </div>
        {template.status === 'approved' && <span className="text-xs text-gray-500">In use</span>}
        {template.status === 'proposed' && <span className="text-xs text-gray-500">Waits for your review under Suggested automations</span>}
        {!template.status && (
          <Button size="sm" disabled={use.isPending} onClick={() => use.mutate()} aria-label={`Use the template ${template.name}`}>
            {use.isPending ? 'Adding…' : 'Use this template'}
          </Button>
        )}
      </div>
      <p className="text-sm text-gray-700 dark:text-gray-300">{template.summary}</p>
      <p className="text-xs text-gray-500">
        Tools: {template.tools.map((tool) => tool.name).join(', ')}.
        {needsOk.length > 0 && ` You switched off for automations: ${needsOk.map((tool) => tool.name).join(', ')}. The review card asks whether this one may use them.`}
      </p>
      {use.isError && (
        <p role="alert" className="text-sm text-red-600">
          {refusal(use.error)}
        </p>
      )}
    </li>
  );
};

/**
 * Ready-made automations to start from. Using one only adds it to Suggested automations: it runs after the user
 * approved it there. Shows nothing while there is no template the user's connections allow.
 */
export const AutomationTemplates: React.FC = () => {
  const [isOpen, setIsOpen] = useState(false);
  const { data: templates = [], refetch } = useQuery({ queryKey: automationTemplatesQueryKey, queryFn: automationTemplatesApi.list });
  const toggle = () => {
    if (!isOpen) void refetch(); // an automation deleted since would still read "In use"
    setIsOpen(!isOpen);
  };
  if (templates.length === 0) return null;
  return (
    <Card data-testid="automation-templates">
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-bold">
          <LayoutTemplate size={18} aria-hidden="true" /> Start from a template
        </h3>
        <Button size="sm" variant="ghost" aria-expanded={isOpen} onClick={toggle}>
          {isOpen ? 'Hide' : `Show ${templates.length}`}
        </Button>
      </CardHeader>
      {isOpen && (
        <CardContent className="space-y-3">
          <p className="text-sm text-gray-600 dark:text-gray-300">
            A template does nothing by itself. It is added to Suggested automations, where you read what it will do, choose its tools and approve it.
          </p>
          <ul className="space-y-3">
            {templates.map((template) => (
              <TemplateRow key={template.id} template={template} />
            ))}
          </ul>
        </CardContent>
      )}
    </Card>
  );
};
