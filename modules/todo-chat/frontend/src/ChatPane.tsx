import { useEffect, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent, ReactNode } from 'react';
import Markdown from 'react-markdown';
import { janusApi } from './api/janus';
import { describeApproval } from './approval';
import { applyChatEvent, closeApprovals, dropApproval, formatArguments, toolLabel } from './chat';
import { errorText } from './labels';
import type { ApprovalDecision, ApprovalRequest, ChatMessage, ConnectionSettings, Conversation, PlannerTask } from './types';

/** `asking` while Janus waits for an approval. */
export type ChatState = 'idle' | 'busy' | 'asking';

type ChatPaneProps = {
  settings: ConnectionSettings;
  conversations: Conversation[];
  tasks: PlannerTask[];
  today: Date;
  input: string;
  onInput: (text: string) => void;
  onSettings: (settings: ConnectionSettings) => void;
  /** A reply is complete, so tasks and conversations may have changed. */
  onReplied: () => Promise<void>;
  onState: (state: ChatState) => void;
  onError: (reason: unknown) => void;
  /** Notices that belong above the message field. */
  children?: ReactNode;
};

export function ChatPane({ settings, conversations, tasks, today, input, onInput, onSettings, onReplied, onState, onError, children }: ChatPaneProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusy] = useState(false);
  /** What stands above the message field. */
  const [view, setView] = useState<'closed' | 'messages' | 'history'>('closed');
  /** The conversation whose messages are in the transcript. */
  const [loadedId, setLoadedId] = useState<number | null>(null);
  const shownConversation = useRef<number | null>(null);
  const transcript = useRef<HTMLDivElement>(null);
  const conversationId = settings.conversation_id;
  // Sending waits for the history, which replaces the transcript when it arrives.
  const loading = conversationId !== null && loadedId !== conversationId;

  useEffect(() => {
    if (conversationId === shownConversation.current) return;
    shownConversation.current = conversationId;
    if (conversationId === null) return;
    janusApi.getConversation(conversationId).then((conversation) => {
      if (shownConversation.current === conversationId) setMessages(conversation.messages);
    }).catch(onError).finally(() => {
      if (shownConversation.current === conversationId) setLoadedId(conversationId);
    });
  }, [conversationId, onError]);

  useEffect(() => {
    const element = transcript.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [messages, view]);

  const asking = messages.some((message) => message.approvals?.length);
  const state: ChatState = asking ? 'asking' : busy ? 'busy' : 'idle';
  useEffect(() => onState(state), [onState, state]);

  async function openConversation(id: number | null) {
    setView('messages');
    if (id === conversationId && id !== null) return;
    try {
      const next = await janusApi.setConversationId(id);
      setMessages([]);
      onSettings(next);
    } catch (reason) {
      onError(reason);
    }
  }

  async function send() {
    const prompt = input.trim();
    if (!prompt || busy || loading) return;
    onInput('');
    setBusy(true);
    setView('messages');
    setMessages((current) => [...current, { role: 'user', content: prompt }]);
    try {
      await janusApi.sendChat(prompt, 'todo tree', (event) => {
        if (event.type === 'conversation') {
          shownConversation.current = event.id;
          setLoadedId(event.id);
        }
        setMessages((current) => applyChatEvent(current, event));
      });
    } catch (reason) {
      setMessages(closeApprovals);
      onError(`Der Chat ist abgebrochen: ${errorText(reason)}`);
    }
    setBusy(false);
    try {
      onSettings(await janusApi.settings());
      await onReplied();
    } catch (reason) {
      onError(reason);
    }
  }

  async function answer(request: ApprovalRequest, decision: ApprovalDecision) {
    try {
      await janusApi.answerApproval(request.call_id, decision);
      setMessages((current) => dropApproval(current, request.call_id));
    } catch (reason) {
      onError(reason);
    }
  }

  function sendOnEnter(event: KeyboardEvent) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send();
    }
  }

  const last = messages[messages.length - 1];
  const thinking = busy && !(last?.role === 'assistant' && (last.content || last.tool_calls?.length || last.approvals?.length));

  const title = conversations.find((conversation) => conversation.id === conversationId)?.title ?? (conversationId === null ? 'Neues Gespräch' : 'Gespräch');
  const toggle = (next: 'messages' | 'history') => setView(view === next ? 'closed' : next);

  return (
    <section
      className="chat"
      aria-label="Chat"
      onKeyDown={(event) => {
        if (event.key !== 'Escape' || view === 'closed') return;
        event.preventDefault();
        setView('closed');
      }}
    >
      <div className="chat-heading">
        <button className="chat-title" aria-expanded={view === 'messages'} onClick={() => toggle('messages')}>{title}</button>
        <button aria-expanded={view === 'history'} disabled={busy} onClick={() => toggle('history')}>Verlauf</button>
      </div>
      {view === 'history' && (
        <ul className="history">
          <li><button onClick={() => void openConversation(null)}>+ Neues Gespräch</button></li>
          {conversations.map((conversation) => <li key={conversation.id}><button aria-current={conversation.id === conversationId} onClick={() => void openConversation(conversation.id)}>{conversation.title || `Gespräch ${conversation.id}`}</button></li>)}
        </ul>
      )}
      {view === 'messages' && (
        <div className="messages" ref={transcript} role="log" aria-label="Nachrichten" aria-busy={busy}>
          {!messages.length && !loading && (
            <>
              <div className="reply">Ich helfe dir beim Zerlegen, Sortieren und Verschieben. Bevor ich etwas ändere, frage ich dich.</div>
              <div className="chips">{SUGGESTIONS.map((text) => <button key={text} className="chip" onClick={() => onInput(text)}>{text}</button>)}</div>
            </>
          )}
          {messages.map((message, index) => <Message key={index} message={message} tasks={tasks} today={today} onAnswer={answer} onError={onError} />)}
          {thinking && <p className="aside">Ich denke nach …</p>}
        </div>
      )}
      {children}
      {asking && view !== 'messages' && <div className="bar" role="status"><span>Ich brauche dein Ja</span><button onClick={() => setView('messages')}>Ansehen</button></div>}
      <form onSubmit={(event: FormEvent) => { event.preventDefault(); void send(); }} className="field">
        <textarea id="chat-input" aria-label="Nachricht" value={input} onChange={(event) => onInput(event.target.value)} onKeyDown={sendOnEnter} placeholder="Schreib mir …" rows={1} />
        {busy ? <button type="button" onClick={() => void janusApi.stopChat().catch(onError)}>Stopp</button> : <button disabled={loading}>Senden</button>}
      </form>
    </section>
  );
}

const SUGGESTIONS = ['Was ist heute dran?', 'Zerleg meine wichtigste Aufgabe in Schritte.', 'Räum meine Liste auf.'];

type MessageProps = {
  message: ChatMessage;
  tasks: PlannerTask[];
  today: Date;
  onAnswer: (request: ApprovalRequest, decision: ApprovalDecision) => Promise<void>;
  onError: (reason: unknown) => void;
};

function Message({ message, tasks, today, onAnswer, onError }: MessageProps) {
  if (message.role === 'user') return <div className="question">{message.content}</div>;
  return (
    <>
      {message.tool_calls?.map((call) => <p key={call.call_id} className="aside">{toolLabel(call)}</p>)}
      {message.content && (
        <div className="reply">
          <Markdown
            components={{
              a: ({ href, children }) => <a href={href} onClick={(event) => { event.preventDefault(); if (href) janusApi.openLink(href).catch(onError); }}>{children}</a>,
              // A picture address in a reply could carry data out, so only its description shows.
              img: ({ alt }) => <>{alt}</>,
            }}
          >
            {message.content}
          </Markdown>
        </div>
      )}
      {message.approvals?.map((request) => <ApprovalCard key={request.call_id} request={request} tasks={tasks} today={today} onAnswer={onAnswer} />)}
    </>
  );
}

function ApprovalCard({ request, tasks, today, onAnswer }: { request: ApprovalRequest } & Pick<MessageProps, 'tasks' | 'today' | 'onAnswer'>) {
  const [answering, setAnswering] = useState(false);
  const { question, yes, subject, changes } = describeApproval(request, tasks, today);
  async function choose(decision: ApprovalDecision) {
    setAnswering(true);
    await onAnswer(request, decision);
    setAnswering(false);
  }
  return (
    <div className="approval" role="group" aria-label={question}>
      <strong>{question}</strong>
      {subject === null
        ? <p>{request.display_name || request.tool_name}{request.reason && `: ${request.reason}`}</p>
        : <div className="approval-text"><p>{subject}{changes.length > 0 && ':'}</p>{changes.map((change) => <p key={change}>{change}</p>)}</div>}
      <details open={subject === null}><summary>Genau ansehen</summary><pre>{request.tool_name}{'\n'}{formatArguments(request)}</pre></details>
      {request.args_truncated && <p>Die Angaben sind gekürzt. Ganz siehst du sie in Janus im Browser.</p>}
      <div className="approval-actions">
        <button className="primary" disabled={answering} onClick={() => void choose('approve')}>{yes}</button>
        <button disabled={answering} onClick={() => void choose('always')}>Immer erlauben</button>
        <button className="plain" disabled={answering} onClick={() => void choose('deny')}>Nein</button>
      </div>
    </div>
  );
}
