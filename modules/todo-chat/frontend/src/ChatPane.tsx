import { useEffect, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent } from 'react';
import { janusApi } from './api/janus';
import { applyChatEvent, closeApprovals, dropApproval, formatArguments, toolLabel } from './chat';
import type { ApprovalDecision, ApprovalRequest, ChatMessage, ConnectionSettings, Conversation } from './types';

type ChatPaneProps = {
  settings: ConnectionSettings;
  conversations: Conversation[];
  input: string;
  onInput: (text: string) => void;
  onSettings: (settings: ConnectionSettings) => void;
  /** A reply is complete, so tasks and conversations may have changed. */
  onReplied: () => Promise<void>;
  onError: (reason: unknown) => void;
};

export function ChatPane({ settings, conversations, input, onInput, onSettings, onReplied, onError }: ChatPaneProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusy] = useState(false);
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
  }, [messages]);

  async function openConversation(id: number | null) {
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
      onError(`Chat unavailable: ${String(reason)}`);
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

  return (
    <section className="chat-pane">
      <div className="pane-heading"><div><h2>Chat</h2><span className="muted">{settings.username}</span></div><div className="chat-controls"><select aria-label="Conversation" disabled={busy} value={conversationId ?? ''} onChange={(event) => void openConversation(event.target.value ? Number(event.target.value) : null)}><option value="">New conversation</option>{conversations.map((conversation) => <option key={conversation.id} value={conversation.id}>{conversation.title || `Conversation ${conversation.id}`}</option>)}</select></div></div>
      <div className="chat-content" ref={transcript} role="log" aria-label="Messages" aria-busy={busy}>
        {!messages.length && <><div className="assistant-bubble"><span className="bubble-kicker">JANUS</span>Ask me to break down, prioritize, or update your tasks. I ask for your approval before I change one.</div><div className="quick-prompts"><button onClick={() => onInput('What should I focus on today?')}>Focus for today</button><button onClick={() => onInput('Break my highest priority task into steps.')}>Break down a task</button><button onClick={() => onInput('Clean up my task list and suggest priorities.')}>Tidy my list</button></div></>}
        {messages.map((message, index) => <Message key={index} message={message} onAnswer={answer} />)}
        {thinking && <p className="muted">Thinking…</p>}
      </div>
      <form onSubmit={(event: FormEvent) => { event.preventDefault(); void send(); }} className="chat-form">
        <textarea aria-label="Message" value={input} onChange={(event) => onInput(event.target.value)} onKeyDown={sendOnEnter} placeholder="What should we plan?" rows={2} />
        {busy ? <button type="button" className="secondary" onClick={() => void janusApi.stopChat().catch(onError)}>Stop</button> : <button className="primary" disabled={loading}>Send</button>}
      </form>
    </section>
  );
}

function Message({ message, onAnswer }: { message: ChatMessage; onAnswer: (request: ApprovalRequest, decision: ApprovalDecision) => Promise<void> }) {
  if (message.role === 'user') return <div className="user-bubble">{message.content}</div>;
  return (
    <>
      {message.tool_calls?.map((call) => <p key={call.call_id} className="tool-call">{toolLabel(call)}</p>)}
      {message.content && <div className="assistant-bubble response">{message.content}</div>}
      {message.approvals?.map((request) => <ApprovalCard key={request.call_id} request={request} onAnswer={onAnswer} />)}
    </>
  );
}

function ApprovalCard({ request, onAnswer }: { request: ApprovalRequest; onAnswer: (request: ApprovalRequest, decision: ApprovalDecision) => Promise<void> }) {
  const [answering, setAnswering] = useState(false);
  const title = request.display_name || request.tool_name;
  async function choose(decision: ApprovalDecision) {
    setAnswering(true);
    await onAnswer(request, decision);
    setAnswering(false);
  }
  return (
    <div className="approval-card" role="group" aria-label={`Approve ${title}`}>
      <strong>{title}</strong>
      {request.reason && <p>{request.reason}</p>}
      <pre>{formatArguments(request)}</pre>
      {request.args_truncated && <p>These details are cut off. Open Janus in the browser to see all of them.</p>}
      <div className="approval-actions">
        <button className="primary" disabled={answering} onClick={() => void choose('approve')}>Approve</button>
        <button className="secondary" disabled={answering} onClick={() => void choose('always')}>Always allow</button>
        <button className="secondary" disabled={answering} onClick={() => void choose('deny')}>Deny</button>
      </div>
    </div>
  );
}
