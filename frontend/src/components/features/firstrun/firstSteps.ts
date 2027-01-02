/** What the last step asks Janus, so that the first answer already shows what was connected. */
export const FIRST_QUESTION = 'What can you do for me now, with what I have set up so far?';

export type FirstStepId = 'model' | 'mailbox' | 'calendar' | 'answer';

export interface FirstStep {
  id: FirstStepId;
  title: string;
  why: string;
}

export const FIRST_STEPS: FirstStep[] = [
  {
    id: 'model',
    title: 'Choose a model',
    why: 'Janus thinks with a language model. Pick a provider, enter its key and test the connection.',
  },
  {
    id: 'mailbox',
    title: 'Connect a mailbox',
    why: 'With a mailbox Janus sorts incoming mail, finds what matters and can answer questions about it.',
  },
  {
    id: 'calendar',
    title: 'Connect a calendar',
    why: 'With a calendar Janus knows your day, offers time for what is due and can add events for you.',
  },
  {
    id: 'answer',
    title: 'Your first answer',
    why: 'Ask Janus what it can do for you now. The answer opens in the main chat.',
  },
];
