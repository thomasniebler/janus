import type { Email } from '../../types';

/** The mails of the list by conversation, each where its newest mail stands; mail without a conversation stands alone. */
export const groupByConversation = (emails: Email[]): Email[][] => {
  const groups: Email[][] = [];
  const byKey = new Map<string, Email[]>();
  for (const email of emails) {
    const known = email.conversation_key ? byKey.get(email.conversation_key) : undefined;
    if (known) {
      known.push(email);
      continue;
    }
    const group = [email];
    if (email.conversation_key) byKey.set(email.conversation_key, group);
    groups.push(group);
  }
  return groups;
};
