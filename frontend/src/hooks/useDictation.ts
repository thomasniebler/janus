import { useCallback, useEffect, useRef, useState } from 'react';

import { getSpeechEngine, speechLanguage, type RecognitionSession } from '../lib/speech/speechEngine';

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
export const useDictation = (onText: (text: string) => void): Dictation => {
  const engine = getSpeechEngine();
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
      { lang: speechLanguage(), continuous: true },
      {
        onInterim: setInterim,
        onFinal: (text) => text && onTextRef.current(text),
        onError: (kind) => {
          if (kind === 'not-allowed') setError('Allow microphone access for this site to dictate.');
          else if (kind !== 'no-speech' && kind !== 'aborted') setError('Dictation stopped working.');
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
  }, [engine]);

  useEffect(() => () => sessionRef.current?.abort(), []);

  return { supported: engine.canListen, listening, interim, error, toggle, stop };
};
