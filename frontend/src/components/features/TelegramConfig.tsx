import React, { useState } from 'react';
import { Send } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { telegramApi } from '../../telegramApi';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { Input } from '../ui/Input';
import { HelpTip } from '../ui/HelpTip';

const errorMessage = (error: unknown): string => {
  if (error && typeof error === 'object' && 'response' in error) {
    const detail = (error as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof detail === 'string') return detail;
  }
  return 'The Telegram request could not be completed.';
};

/** Settings -> Connections -> Messaging -> Telegram: your own bot, linked to your own chat (JAN-405). */
export const TelegramConfig: React.FC = () => {
  const queryClient = useQueryClient();
  const [token, setToken] = useState('');
  const [tested, setTested] = useState(false);
  const { data: status } = useQuery({
    queryKey: ['telegram'],
    queryFn: async () => (await telegramApi.status()).data,
    // While waiting for the /start message, look for the pairing every few seconds.
    refetchInterval: (query) => (query.state.data?.connected && !query.state.data.linked ? 3000 : false),
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['telegram'] });
  const connect = useMutation({ mutationFn: () => telegramApi.connect(token.trim()), onSuccess: () => { setToken(''); refresh(); } });
  const sendTest = useMutation({ mutationFn: () => telegramApi.sendTest(), onSuccess: () => setTested(true) });
  const disconnect = useMutation({ mutationFn: () => telegramApi.disconnect(), onSuccess: () => { setTested(false); refresh(); } });
  const setChat = useMutation({
    mutationFn: (enabled: boolean) => telegramApi.setChat(enabled),
    onSuccess: (response) => queryClient.setQueryData(['telegram'], response.data),
  });
  const error = connect.error ?? setChat.error ?? sendTest.error ?? disconnect.error;

  return (
    <Card data-testid="telegram-config">
      <CardHeader>
        <div className="flex items-center gap-1">
          <h3 className="flex items-center gap-2 font-bold"><Send size={16} /> Telegram</h3>
          <HelpTip label="Telegram">
            Connect your own bot, made with @BotFather. Janus reaches you there when something is urgent, and you can chat with it.
          </HelpTip>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {status?.connected ? (
          <>
            <p className="text-sm">
              Bot <span className="font-mono">@{status.bot_username}</span> ·{' '}
              {status.linked ? <span className="text-green-500">linked to your chat</span> : 'waiting for your chat'}
            </p>
            {!status.linked && status.pairing_code && (
              <p className="text-sm" data-testid="telegram-pairing">
                Open @{status.bot_username} in Telegram and send <code className="font-mono">/start {status.pairing_code}</code>.
              </p>
            )}
            {status.linked && (
              <div className="space-y-1">
                <div className="flex items-center gap-1">
                  <label className="flex items-center gap-3 text-sm font-medium text-gray-700 dark:text-gray-200">
                    <input
                      type="checkbox"
                      checked={status.chat_enabled ?? false}
                      disabled={setChat.isPending}
                      onChange={(event) => setChat.mutate(event.target.checked)}
                      className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary"
                    />
                    Chat with Janus in Telegram
                  </label>
                  <HelpTip label="Chat with Janus in Telegram">
                    Write or send voice messages; <code>/new</code> starts a new chat. The chats appear here too. While this is on,
                    your messages do not start Telegram triggers.
                  </HelpTip>
                </div>
                <p className="text-xs text-gray-500 dark:text-gray-400">Telegram can read these chats: they are not end-to-end encrypted.</p>
              </div>
            )}
            {status.last_error && <p className="text-sm text-amber-400">Last problem: {status.last_error}</p>}
            <div className="flex flex-wrap gap-2">
              {status.linked && (
                <Button size="sm" variant="secondary" isLoading={sendTest.isPending} onClick={() => sendTest.mutate()}>Send test message</Button>
              )}
              <Button size="sm" variant="ghost" isLoading={disconnect.isPending} onClick={() => disconnect.mutate()}>Disconnect</Button>
            </div>
            {tested && <p className="text-sm text-green-500">Test message sent.</p>}
          </>
        ) : (
          <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); connect.mutate(); }}>
            <div className="min-w-64 flex-1">
              <Input label="Bot token" type="password" autoComplete="off" value={token} onChange={(event) => setToken(event.target.value)} placeholder="123456789:AA..." />
            </div>
            <Button type="submit" size="sm" disabled={!token.trim()} isLoading={connect.isPending}>Connect</Button>
          </form>
        )}
        {error && <p className="text-sm text-red-400">{errorMessage(error)}</p>}
      </CardContent>
    </Card>
  );
};
