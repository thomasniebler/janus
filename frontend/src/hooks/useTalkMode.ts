import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';

import { useChatSession, type ChatMessage } from '../contexts/chatSession';
import { speechErrorDetail } from '../lib/speech/speechError';
import type { RecognitionSession, SpeechEngine } from '../lib/speech/speechEngine';
import { takeSentences, toSpeakableText } from '../lib/speech/speakable';
import type { Speech } from './useSpeech';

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
  /** What was said, as sent (trimmed). */
  heard: string;
  /**
   * The last user message before it was sent. Tracked by identity, not index, because the session
   * trims old messages; user messages are never rewritten, so the identity holds.
   */
  anchor: ChatMessage | null;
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

const lastUserMessage = (messages: ChatMessage[]): ChatMessage | null => {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (messages[index].role === 'user') return messages[index];
  }
  return null;
};

/**
 * Index of the reply to a voice message, or -1 while there is none: the first assistant message
 * after the user message `heard` that follows `anchor` (the newest such message if the anchor
 * was trimmed away).
 */
export const findReply = (messages: ChatMessage[], heard: string, anchor: ChatMessage | null): number => {
  const isSaid = (message: ChatMessage) => message.role === 'user' && message.content === heard;
  const anchorIndex = anchor ? messages.indexOf(anchor) : -1;
  let said = -1;
  if (anchor && anchorIndex === -1) {
    for (let index = messages.length - 1; index >= 0 && said === -1; index -= 1) if (isSaid(messages[index])) said = index;
  } else {
    said = messages.findIndex((message, position) => position > anchorIndex && isSaid(message));
  }
  if (said === -1) return -1;
  return messages.findIndex((message, position) => position > said && message.role === 'assistant');
};

/** Reads the reply aloud, sentence by sentence, as it streams in. */
const useReplyReader = ({ engine, lang, replyRef, roundRef, active, messages, replyRunning, onSpeaking, onDone }: ReaderOptions) => {
  useEffect(() => {
    const reply = replyRef.current;
    if (!active || !reply || reply.complete) return;
    const index = findReply(messages, reply.heard, reply.anchor);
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

export const useTalkMode = ({ engine, lang, conversationId }: Speech): TalkMode => {
  const { messages, isBusy, sendText, stopReply } = useChatSession();
  const [state, setState] = useState<TalkState>('off');
  const [interim, setInterim] = useState('');
  const [error, setError] = useState<string | null>(null);

  const sessionRef = useRef<RecognitionSession | null>(null);
  const replyRef = useRef<ReplyTracker | null>(null);
  const silentRoundsRef = useRef(0);
  // Bumped whenever talk mode moves on, so callbacks of an earlier round are ignored.
  const roundRef = useRef(0);
  const lastUserRef = useRef<ChatMessage | null>(lastUserMessage(messages));
  useEffect(() => {
    lastUserRef.current = lastUserMessage(messages);
  }, [messages]);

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
      replyRef.current = { heard: heard.trim(), anchor: lastUserRef.current, spokenUpTo: 0, outstanding: 0, complete: false };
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
      { lang, continuous: false, conversationId },
      {
        onInterim: (text) => round === roundRef.current && setInterim(text),
        onFinal: (text) => {
          if (round === roundRef.current) heard = `${heard} ${text}`.trim();
        },
        onError: (kind, cause) => {
          if (round !== roundRef.current || kind === 'no-speech' || kind === 'aborted') return;
          roundRef.current += 1;
          fail(
            kind === 'not-allowed'
              ? 'Janus cannot use the microphone. Allow microphone access for this site and try again.'
              : (speechErrorDetail(cause) ?? 'Speech recognition stopped working. Try again, or type instead.')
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
  }, [conversationId, engine, fail, lang, send, silence]);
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
