import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { MessageCircle } from 'lucide-react';
import { characterSampleApi } from '../../lib/characterSample';
import type { CharacterProfileUpdate } from '../../types';
import { Button } from '../ui/Button';
import { Card, CardContent, CardHeader } from '../ui/Card';
import { HelpTip } from '../ui/HelpTip';

interface CharacterSampleCardProps {
  /** The character as edited right now, or null when it is incomplete (the caller says why). */
  getCharacter: () => CharacterProfileUpdate | null;
}

/** Answers one message as the unsaved character, so its owner hears the voice before saving. */
export const CharacterSampleCard: React.FC<CharacterSampleCardProps> = ({ getCharacter }) => {
  const [message, setMessage] = useState('Good morning, what is on today?');
  const sample = useMutation({
    mutationFn: async (character: CharacterProfileUpdate) => (await characterSampleApi.get(character, message.trim())).data,
  });

  const run = () => {
    const character = getCharacter();
    if (character) sample.mutate(character);
  };
  const error = sample.isError ? 'Could not get a sample reply.' : sample.data?.error;

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-1">
          <h3 className="font-bold">How it sounds</h3>
          <HelpTip label="How it sounds">
            One answer from your chat model with your unsaved text and the saved adaptive state below. The day in it is invented.
          </HelpTip>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            aria-label="Your message"
            value={message}
            maxLength={500}
            onChange={(event) => setMessage(event.target.value)}
            onKeyDown={(event) => {
              // Enter asks for the sample; it must not save the form around this card.
              if (event.key !== 'Enter') return;
              event.preventDefault();
              if (message.trim() && !sample.isPending) run();
            }}
            className="w-full min-w-0 flex-1 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/50"
          />
          <Button
            type="button"
            size="sm"
            variant="outline"
            icon={<MessageCircle size={14} />}
            isLoading={sample.isPending}
            disabled={!message.trim()}
            onClick={run}
          >
            Hear a sample
          </Button>
        </div>
        {sample.data?.reply && (
          <p data-testid="character-sample-reply" className="whitespace-pre-wrap rounded-xl bg-gray-50 dark:bg-gray-900 p-3 text-sm">
            {sample.data.reply}
          </p>
        )}
        {error && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  );
};
