import { useCallback, useEffect, useRef, useState } from 'react';

import { speechErrorDetail } from '../lib/speech/speechError';
import type { RecognitionSession } from '../lib/speech/speechEngine';
import type { Speech } from './useSpeech';

export interface Dictation {
  supported: boolean;
  listening: boolean;
  /** Words heard but not final yet. */
  interim: string;
  error: string | null;
  toggle: () => void;
  stop: () => void;
}

/**
 * Dictation into the chat input: each finished phrase is handed to `onText`, which the
 * composer appends to the draft. The user still reviews and sends the message.
 */
export const useDictation = ({ engine, lang, conversationId }: Speech, onText: (text: string) => void): Dictation => {
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState('');
  const [error, setError] = useState<string | null>(null);
  const sessionRef = useRef<RecognitionSession | null>(null);
  const onTextRef = useRef(onText);
  useEffect(() => {
    onTextRef.current = onText;
  }, [onText]);

  const stop = useCallback(() => {
    sessionRef.current?.stop();
  }, []);

  const toggle = useCallback(() => {
    if (sessionRef.current) {
      sessionRef.current.stop();
      return;
    }
    setError(null);
    const session = engine.listen(
      { lang, continuous: true, conversationId },
      {
        onInterim: setInterim,
        onFinal: (text) => text && onTextRef.current(text),
        onError: (kind, cause) => {
          if (kind === 'not-allowed') setError('Allow microphone access for this site to dictate.');
          else if (kind !== 'no-speech' && kind !== 'aborted') setError(speechErrorDetail(cause) ?? 'Dictation stopped working.');
        },
        onEnd: () => {
          sessionRef.current = null;
          setListening(false);
          setInterim('');
        },
      }
    );
    if (!session) {
      setError('This browser cannot recognise speech.');
      return;
    }
    sessionRef.current = session;
    setListening(true);
  }, [conversationId, engine, lang]);

  useEffect(() => () => sessionRef.current?.abort(), []);

  return { supported: engine.canListen, listening, interim, error, toggle, stop };
};
