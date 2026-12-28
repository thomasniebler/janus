/**
 * Keeps the app alive when the browser translates the page.
 *
 * Safari and Chrome replace React's text nodes with `<font>` elements. When React later removes such a
 * node, or inserts something before it, the DOM throws `NotFoundError` and the whole view crashes
 * (https://github.com/facebook/react/issues/11538). A node that is no longer where React left it
 * counts as removed, and an insertion before one goes to the end of the parent. A translated text can
 * then stay on screen until the view is drawn anew.
 */
export const tolerateTranslatedPage = (prototype: Node = Node.prototype): void => {
  const { removeChild, insertBefore } = prototype;

  prototype.removeChild = function <T extends Node>(this: Node, child: T): T {
    if (child instanceof Node && child.parentNode !== this) return child;
    return removeChild.call(this, child) as T;
  };

  prototype.insertBefore = function <T extends Node>(this: Node, node: T, before: Node | null): T {
    const isStale = before instanceof Node && before.parentNode !== this;
    return insertBefore.call(this, node, isStale ? null : before) as T;
  };
};
