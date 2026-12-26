import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';

import { createServerSpeechEngine } from '../lib/speech/serverSpeech';
import { getSpeechEngine, hasSpeechEngineOverride, speechLanguage, type SpeechEngine } from '../lib/speech/speechEngine';
import { speechApi, speechQueryKey } from '../speechApi';

export interface Speech {
  engine: SpeechEngine;
  /** BCP 47 language to listen and speak in. */
  lang: string;
  /** The conversation being talked in: its last lines help recognition. */
  conversationId: number | null;
}

/** The speech engine chat uses: the providers chosen in Settings, else the browser's own. */
export const useSpeech = (conversationId: number | null): Speech => {
  const overridden = hasSpeechEngineOverride();
  const { data: status } = useQuery({
    queryKey: speechQueryKey,
    queryFn: async () => (await speechApi.status()).data,
    enabled: !overridden,
    staleTime: 60_000,
  });
  const browser = getSpeechEngine();
  const engine = useMemo(
    () =>
      !overridden && status && (status.speech_ready || status.voice_ready)
        ? createServerSpeechEngine(status, browser)
        : browser,
    [browser, overridden, status]
  );
  return { engine, lang: status?.speech_language || speechLanguage(), conversationId };
};
