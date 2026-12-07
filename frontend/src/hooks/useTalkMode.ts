import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';

import { useChatSession, type ChatMessage } from '../contexts/chatSession';
import { getSpeechEngine, speechLanguage, type RecognitionSession, type SpeechEngine } from '../lib/speech/speechEngine';
import { takeSentences, toSpeakableText } from '../lib/speech/speakable';

/**
 * Talk mode: a spoken conversation with Janus.
 *
 * `listening` -> the user pauses -> the phrase is sent as a voice message -> `thinking`
 * -> the reply is read aloud sentence by sentence while it streams (`speaking`) -> back
 * to `listening`. The microphone is off while Janus speaks, so it never hears itself;
 * `interrupt()` cuts Janus off (and stops a reply still running) to listen again.
 * After a few silent rounds it pauses instead of listening forever.
 */
export type TalkState = 'off' | 'listening' | 'thinking' | 'speaking' | 'paused' | 'error';

/** Silent listening rounds in a row before talk mode pauses. */
const MAX_SILENT_ROUNDS = 3;

interface ReplyTracker {
  /** The reply is the first assistant message at or after this index. */
  fromIndex: number;
  /** Characters of the reply already queued for speech. */
  spokenUpTo: number;
  /** Utterances queued and not read yet. */
  outstanding: number;
  /** The reply ended and all of it was queued. */
  complete: boolean;
}

export interface TalkMode {
  state: TalkState;
  /** What the microphone hears right now. */
  interim: string;
  error: string | null;
  supported: boolean;
  privacyNote: string;
  start: () => void;
  /** Stops Janus speaking (and a reply still running) and listens. */
  interrupt: () => void;
  /** Stops listening and speaking without leaving talk mode. */
  pause: () => void;
  end: () => void;
}

interface ReaderOptions {
  engine: SpeechEngine;
  lang: string;
  replyRef: RefObject<ReplyTracker | null>;
  roundRef: RefObject<number>;
  active: boolean;
  messages: ChatMessage[];
  replyRunning: boolean;
  onSpeaking: () => void;
  /** The whole reply was read aloud. */
  onDone: () => void;
}

/** Reads the reply aloud, sentence by sentence, as it streams in. */
const useReplyReader = ({ engine, lang, replyRef, roundRef, active, messages, replyRunning, onSpeaking, onDone }: ReaderOptions) => {
  useEffect(() => {
    const reply = replyRef.current;
    if (!active || !reply || reply.complete) return;
    const index = messages.findIndex((message, position) => position >= reply.fromIndex && message.role === 'assistant');
    if (index === -1) return;
    const done = !replyRunning;
    const round = roundRef.current;
    const finishIfRead = () => {
      if (round === roundRef.current && reply.complete && reply.outstanding === 0) onDone();
    };
    const { sentences, consumed } = takeSentences(messages[index].content.slice(reply.spokenUpTo), done);
    reply.spokenUpTo += consumed;
    for (const text of sentences.map(toSpeakableText).filter(Boolean)) {
      reply.outstanding += 1;
      engine.speak(text, lang, () => {
        if (round !== roundRef.current) return;
        reply.outstanding -= 1;
        finishIfRead();
      });
    }
    if (reply.outstanding > 0) onSpeaking();
    if (done) {
      reply.complete = true;
      finishIfRead();
    }
  }, [active, engine, lang, messages, onDone, onSpeaking, replyRef, replyRunning, roundRef]);
};

export const useTalkMode = (): TalkMode => {
  const engine = getSpeechEngine();
  const { messages, isBusy, sendText, stopReply } = useChatSession();
  const [state, setState] = useState<TalkState>('off');
  const [interim, setInterim] = useState('');
  const [error, setError] = useState<string | null>(null);
  const lang = speechLanguage();

  const sessionRef = useRef<RecognitionSession | null>(null);
  const replyRef = useRef<ReplyTracker | null>(null);
  const silentRoundsRef = useRef(0);
  // Bumped whenever talk mode moves on, so callbacks of an earlier round are ignored.
  const roundRef = useRef(0);
  const messageCountRef = useRef(messages.length);
  useEffect(() => {
    messageCountRef.current = messages.length;
  }, [messages.length]);

  const silence = useCallback(() => {
    roundRef.current += 1;
    replyRef.current = null;
    const session = sessionRef.current;
    sessionRef.current = null;
    session?.abort();
    engine.cancelSpeech();
    setInterim('');
  }, [engine]);

  const fail = useCallback((message: string) => {
    sessionRef.current = null;
    setError(message);
    setState('error');
  }, []);

  const send = useCallback(
    (heard: string) => {
      replyRef.current = { fromIndex: messageCountRef.current, spokenUpTo: 0, outstanding: 0, complete: false };
      setInterim('');
      setState('thinking');
      if (!sendText(heard, { inputMode: 'voice' })) {
        replyRef.current = null;
        setError('Your message could not be sent: too many messages are already waiting.');
        setState('paused');
      }
    },
    [sendText]
  );

  // A ref, so listening can start its next round from its own end handler.
  const listenRef = useRef<() => void>(() => undefined);
  const listen = useCallback(() => {
    silence();
    setError(null);
    const round = roundRef.current;
    let heard = '';
    const session = engine.listen(
      { lang, continuous: false },
      {
        onInterim: (text) => round === roundRef.current && setInterim(text),
        onFinal: (text) => {
          if (round === roundRef.current) heard = `${heard} ${text}`.trim();
        },
        onError: (kind) => {
          if (round !== roundRef.current || kind === 'no-speech' || kind === 'aborted') return;
          roundRef.current += 1;
          fail(
            kind === 'not-allowed'
              ? 'Janus cannot use the microphone. Allow microphone access for this site and try again.'
              : 'Speech recognition stopped working. Try again, or type instead.'
          );
        },
        onEnd: () => {
          if (round !== roundRef.current) return;
          sessionRef.current = null;
          if (heard) {
            silentRoundsRef.current = 0;
            send(heard);
          } else if ((silentRoundsRef.current += 1) >= MAX_SILENT_ROUNDS) {
            setState('paused');
          } else {
            listenRef.current();
          }
        },
      }
    );
    if (!session) {
      fail('This browser cannot recognise speech. Try Chrome, Edge or Safari, or type instead.');
      return;
    }
    sessionRef.current = session;
    setState('listening');
  }, [engine, fail, lang, send, silence]);
  useEffect(() => {
    listenRef.current = listen;
  }, [listen]);

  const onSpeaking = useCallback(() => setState('speaking'), []);
  useReplyReader({
    engine,
    lang,
    replyRef,
    roundRef,
    active: state === 'thinking' || state === 'speaking',
    messages,
    replyRunning: isBusy,
    onSpeaking,
    onDone: listen,
  });

  const start = useCallback(() => {
    silentRoundsRef.current = 0;
    listen();
  }, [listen]);

  const interrupt = useCallback(() => {
    if (replyRef.current && isBusy) stopReply();
    silentRoundsRef.current = 0;
    listen();
  }, [isBusy, listen, stopReply]);

  const pause = useCallback(() => {
    silence();
    setState('paused');
  }, [silence]);

  const end = useCallback(() => {
    silence();
    setError(null);
    setState('off');
  }, [silence]);

  // Leaving the chat view ends talk mode: no microphone or voice left running unseen.
  useEffect(() => silence, [silence]);

  return {
    state,
    interim,
    error,
    supported: engine.canListen && engine.canSpeak,
    privacyNote: engine.privacyNote,
    start,
    interrupt,
    pause,
    end,
  };
};
