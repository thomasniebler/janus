import { describe, expect, it } from 'vitest';

import { describeActivity, type ChatActivity } from './chatActivity';

const base: ChatActivity = {
  name: 'Janus',
  isBusy: true,
  isChatting: true,
  isStopping: false,
  activeToolCalls: [],
  replyHasText: false,
};

describe('describeActivity', () => {
  it('says nothing while Janus is idle', () => {
    expect(describeActivity({ ...base, isBusy: false })).toBeNull();
  });

  it('follows the turn from sent to replying', () => {
    expect(describeActivity({ ...base, isChatting: false })).toBe('Janus is getting started…');
    expect(describeActivity(base)).toBe('Janus is thinking…');
    expect(describeActivity({ ...base, replyHasText: true })).toBe('Janus is replying…');
  });

  it('names the tools that run, readably', () => {
    expect(describeActivity({ ...base, activeToolCalls: ['search_emails'] })).toBe('Janus is using search emails…');
    expect(describeActivity({ ...base, name: 'Ada', activeToolCalls: ['a_b', 'c', 'web.fetch'] })).toBe(
      'Ada is using a b, c and web fetch…'
    );
  });

  it('says a stop waits for a running tool', () => {
    expect(describeActivity({ ...base, isStopping: true })).toBe('Stopping…');
    expect(describeActivity({ ...base, isStopping: true, activeToolCalls: ['send_mail'] })).toBe(
      'Stopping after send mail finishes…'
    );
  });
});
