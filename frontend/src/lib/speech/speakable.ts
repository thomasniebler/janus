/**
 * Turns Janus's markdown replies into text worth reading aloud, and cuts a reply that is
 * still streaming into whole sentences, so talk mode starts speaking before it ends.
 */

const FENCE = /```/g;

/** Plain, speakable text: no markdown syntax, code blocks, images, URLs or emoji. */
export const toSpeakableText = (markdown: string): string =>
  markdown
    .replace(/```[\s\S]*?(```|$)/g, ' ') // fenced code: not worth reading out
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ') // images
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1') // links: their text
    .replace(/https?:\/\/\S+/g, ' ') // bare URLs
    .replace(/`([^`]*)`/g, '$1') // inline code: its text
    .replace(/^\s{0,3}#{1,6}\s+/gm, '') // headings
    .replace(/^\s*>\s?/gm, '') // quotes
    .replace(/^\s*(?:[-*+]|\d+[.)])\s+/gm, '') // list markers
    .replace(/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/gm, '') // table rules
    .replace(/^.*\|.*$/gm, (row) => // table rows: their cells, one sentence each
      `${row
        .split('|')
        .map((cell) => cell.trim())
        .filter(Boolean)
        .join(', ')}.`
    )
    .replace(/(\*\*|__|\*|_|~~)(?=\S)([\s\S]*?\S)\1/g, '$2') // emphasis
    .replace(/<[^>]+>/g, ' ') // HTML
    .replace(/\p{Extended_Pictographic}\uFE0F?/gu, '') // emoji
    .replace(/\s+/g, ' ')
    .replace(/^[\s,]+|[\s,]+$/g, '')
    .trim();

const insideOpenFence = (text: string): boolean => ((text.match(FENCE)?.length ?? 0) % 2) === 1;

/**
 * Splits `text` (the part of a reply not read yet) into the sentences that are complete
 * and what is left. With `final`, the rest is complete too. Never cuts inside a code
 * fence, so a block is dropped whole by `toSpeakableText`.
 */
export const takeSentences = (text: string, final: boolean): { sentences: string[]; consumed: number } => {
  if (final) return { sentences: text.trim() ? [text] : [], consumed: text.length };
  const boundary = /(?:[.!?…]["')\]]*\s+|\n\s*\n|\n(?=\s*(?:[-*+]|\d+[.)])\s))/g;
  const sentences: string[] = [];
  let start = 0;
  let match: RegExpExecArray | null;
  while ((match = boundary.exec(text)) !== null) {
    const end = match.index + match[0].length;
    const piece = text.slice(start, end);
    if (insideOpenFence(text.slice(0, end))) continue;
    if (piece.trim()) sentences.push(piece);
    start = end;
  }
  return { sentences, consumed: start };
};
