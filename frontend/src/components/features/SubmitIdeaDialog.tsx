import React, { useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { useMutation } from '@tanstack/react-query';

import { linearApi } from '../../api';
import { Button } from '../ui/Button';
import { Input } from '../ui/Input';
import { Modal } from '../ui/Modal';

interface SubmitIdeaDialogProps {
  /** What the description starts with: Janus's last reply. */
  initialBody: string;
  onClose: () => void;
}

/** Files an idea from the chat as a Linear issue. */
export const SubmitIdeaDialog: React.FC<SubmitIdeaDialogProps> = ({ initialBody, onClose }) => {
  const [issueTitle, setIssueTitle] = useState('');
  const [issueBody, setIssueBody] = useState(initialBody);
  const [issueFeedback, setIssueFeedback] = useState<{ status: 'success' | 'error'; message: string; url?: string } | null>(null);

  const createIssueMutation = useMutation({
    mutationFn: (data: { title: string; body: string }) =>
      linearApi.createIssue({ title: data.title, description: data.body }),
    onSuccess: (response) => {
      const issue = response.data;
      setIssueFeedback({
        status: 'success',
        message: `Issue created: ${issue.title}`,
        url: issue.url,
      });
      setIssueTitle('');
      setIssueBody('');
    },
    onError: (error: unknown) => {
      const detail =
        error && typeof error === 'object' && 'response' in error
          ? ((error as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? 'Failed to create issue.')
          : 'Failed to create issue.';
      setIssueFeedback({ status: 'error', message: detail });
    },
  });

  return (
    <Modal
      isOpen
      title="Submit Idea as Linear Issue"
      onClose={onClose}
    >
      <div className="space-y-4">
        <p className="text-sm text-gray-500 dark:text-gray-400">
          This will create a new Linear issue in the configured team. The body is pre-filled
          with the last assistant message — edit as needed.
        </p>

        <Input
          label="Issue title"
          value={issueTitle}
          onChange={(e) => setIssueTitle(e.target.value)}
          placeholder="Brief description of the idea"
          required
        />

        <div className="space-y-1">
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">
            Issue description
          </label>
          <textarea
            value={issueBody}
            onChange={(e) => setIssueBody(e.target.value)}
            placeholder="Describe the idea in detail…"
            rows={6}
            className="w-full rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/50 resize-y"
          />
        </div>

        {issueFeedback && (
          <div
            className={`p-3 rounded-xl text-sm flex flex-col gap-1 ${
              issueFeedback.status === 'success'
                ? 'bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-400'
                : 'bg-red-50 text-red-600 dark:bg-red-900/20 dark:text-red-400'
            }`}
          >
            <span className="font-medium">{issueFeedback.message}</span>
            {issueFeedback.url && (
              <a
                href={issueFeedback.url}
                target="_blank"
                rel="noopener noreferrer"
                className="underline text-xs"
              >
                {issueFeedback.url}
              </a>
            )}
          </div>
        )}

        <div className="flex justify-end gap-2 pt-1">
          <Button
            type="button"
            variant="ghost"
            onClick={onClose}
          >
            Cancel
          </Button>
          <Button
            type="button"
            onClick={() => createIssueMutation.mutate({ title: issueTitle, body: issueBody })}
            isLoading={createIssueMutation.isPending}
            disabled={!issueTitle.trim()}
            icon={<ExternalLink size={15} />}
          >
            Create Issue
          </Button>
        </div>
      </div>
    </Modal>
  );
};
