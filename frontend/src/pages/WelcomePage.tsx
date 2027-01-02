import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';

import { authApi } from '../api';
import { FirstSteps } from '../components/features/firstrun/FirstSteps';
import { useChatSession } from '../contexts/chatSession';
import { finishFirstRun } from '../lib/firstRunApi';
import { requestErrorMessage } from '../lib/requestErrors';

/** Where the setup page's admin lands after the first sign-in: three things to connect, then a first answer. */
const WelcomePage: React.FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { sendText } = useChatSession();
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: async () => (await authApi.getMe()).data, retry: false });
  const finish = useMutation({
    mutationFn: finishFirstRun,
    onSuccess: (user) => {
      queryClient.setQueryData(['me'], user);
      navigate('/chat', { replace: true });
    },
  });

  return (
    <div className="mx-auto w-full max-w-[1040px] space-y-5">
      <h1 className="px-1 text-2xl font-bold md:text-3xl uiv4:font-semibold">Welcome to Janus</h1>
      <p className="px-1 text-lg">
        Three things make Janus useful. Each takes a minute, each can wait: everything here is also under Settings.
      </p>
      {finish.error && (
        <p role="alert" className="text-red-600 dark:text-red-400">
          {requestErrorMessage(finish.error, 'That could not be saved. Try again.')}
        </p>
      )}
      <FirstSteps
        isAdmin={me?.is_admin ?? false}
        onAsk={(question) => sendText(question)}
        onDone={() => finish.mutate()}
        isFinishing={finish.isPending}
      />
    </div>
  );
};

export default WelcomePage;
