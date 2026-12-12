import { describe, expect, it } from 'vitest';

import type { ChatMessage } from '../contexts/chatSession';
import { findReply } from './useTalkMode';

const user = (content: string): ChatMessage => ({ role: 'user', content });
const janus = (content: string): ChatMessage => ({ role: 'assistant', content });

describe('findReply', () => {
  it('waits until the voice message has an answer', () => {
    const anchor = user('Earlier');
    const messages = [anchor, janus('Earlier answer')];
    expect(findReply(messages, 'Hello', anchor)).toBe(-1);
    expect(findReply([...messages, user('Hello')], 'Hello', anchor)).toBe(-1);
    expect(findReply([...messages, user('Hello'), janus('Hi')], 'Hello', anchor)).toBe(3);
  });

  it('finds the reply in a full transcript whose oldest messages are trimmed', () => {
    // 50 retained messages: appending the voice message and its reply drops the two oldest,
    // so the reply ends up at index 49, not at the length the transcript had when it was sent.
    const full = Array.from({ length: 50 }, (_, index) => (index % 2 ? janus(`a${index}`) : user(`q${index}`)));
    const anchor = full[48];
    const after = [...full, user('What is on today?'), janus('Two meetings.')].slice(-50);
    expect(findReply(after, 'What is on today?', anchor)).toBe(49);
  });

  it('skips a reply still streaming when the voice message was sent, and an earlier same question', () => {
    const anchor = user('Yes');
    const running = janus('Working on it');
    const messages = [user('Yes'), janus('Old answer'), anchor, running];
    expect(findReply(messages, 'Yes', anchor)).toBe(-1);
    expect(findReply([...messages, user('Yes'), janus('New answer')], 'Yes', anchor)).toBe(5);
  });

  it('falls back to the newest matching message when the anchor was trimmed away', () => {
    const messages = [janus('a'), user('Hello'), janus('b'), user('Hello'), janus('c')];
    expect(findReply(messages, 'Hello', user('gone'))).toBe(4);
    expect(findReply([user('Hello'), janus('first')], 'Hello', null)).toBe(1);
  });
});
