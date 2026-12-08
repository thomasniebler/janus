/** What the chat input says Janus is doing while a reply runs. */
export interface ChatActivity {
  /** The character's name, e.g. "Janus". */
  name: string;
  isBusy: boolean;
  isChatting: boolean;
  isStopping: boolean;
  activeToolCalls: string[];
  /** The running reply already shows text. */
  replyHasText: boolean;
}

/** `search_emails` -> "search emails". */
const humanizeTool = (toolName: string) => toolName.replace(/[_.-]+/g, ' ').trim();

/** "a", "a and b", "a, b and c". */
const joinNames = (names: string[]) =>
  names.length <= 1 ? (names[0] ?? '') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;

/** One short line, or `null` while Janus is idle. */
export const describeActivity = ({
  name,
  isBusy,
  isChatting,
  isStopping,
  activeToolCalls,
  replyHasText,
}: ChatActivity): string | null => {
  if (!isBusy) return null;
  const tools = joinNames(activeToolCalls.map(humanizeTool));
  if (isStopping) return tools ? `Stopping after ${tools} finishes…` : 'Stopping…';
  if (tools) return `${name} is using ${tools}…`;
  if (!isChatting) return `${name} is getting started…`;
  return replyHasText ? `${name} is replying…` : `${name} is thinking…`;
};
