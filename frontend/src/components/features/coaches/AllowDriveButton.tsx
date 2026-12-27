import React from 'react';
import { useMutation } from '@tanstack/react-query';
import { FolderOpen } from 'lucide-react';
import { connectionsApi } from '../../../connectionsApi';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { Button } from '../../ui/Button';

/** Sends the browser to Google's consent screen for Drive; it comes back to Settings -> Connections. */
export const AllowDriveButton: React.FC = () => {
  const allow = useMutation({
    mutationFn: async () => (await connectionsApi.getFilesAuthUrl('google')).data.url,
    onSuccess: (url) => {
      window.location.href = url;
    },
  });
  return (
    <div className="space-y-2">
      <Button icon={<FolderOpen size={16} aria-hidden />} isLoading={allow.isPending} onClick={() => allow.mutate()}>
        Allow Google Drive
      </Button>
      {allow.isError && (
        <p role="alert" className="text-sm font-medium text-red-600 dark:text-red-400">
          {requestErrorMessage(allow.error, 'Could not ask Google for access to Drive.')}
        </p>
      )}
    </div>
  );
};
