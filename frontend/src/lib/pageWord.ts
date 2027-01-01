/** A word as it stands on the page right now. */
export interface PageWord {
  text: string;
  x: number;
  y: number;
  color: string;
  fontFamily: string;
  fontSize: string;
}

const WORD = /\p{L}{4,14}/gu;
const SMALLEST_HEIGHT = 10;

/** Any word in the right half of what is visible of the page, or null. The page itself is only read. */
export const pickPageWord = (): PageWord | null => {
  const page = document.querySelector('main');
  if (!page) return null;
  const found: Array<{ node: Node; match: RegExpMatchArray; rect: DOMRect }> = [];
  const range = document.createRange();
  const walker = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    for (const match of (node.textContent ?? '').matchAll(WORD)) {
      range.setStart(node, match.index);
      range.setEnd(node, match.index + match[0].length);
      const rect = range.getBoundingClientRect();
      const isVisible = rect.height >= SMALLEST_HEIGHT && rect.top > 0 && rect.bottom < window.innerHeight;
      if (isVisible && rect.left > window.innerWidth / 2 && rect.right < window.innerWidth) found.push({ node, match, rect });
    }
  }
  const chosen = found[Math.floor(Math.random() * found.length)];
  if (!chosen?.node.parentElement) return null;
  const { color, fontFamily, fontSize } = getComputedStyle(chosen.node.parentElement);
  return { text: chosen.match[0], x: chosen.rect.left, y: chosen.rect.top, color, fontFamily, fontSize };
};
