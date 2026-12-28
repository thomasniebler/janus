import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { tolerateTranslatedPage } from './translatedPage';

const Status = ({ detail, isOn }: { detail: boolean; isOn: boolean }) => (
  <p>
    {detail && <b>Detail</b>}
    {isOn ? 'On' : null}
    <i>Status</i>
  </p>
);

/** What Safari and Chrome do to a text when they translate the page. */
const translate = (text: Node, translation: string) => {
  const font = document.createElement('font');
  font.textContent = translation;
  (text as ChildNode).replaceWith(font);
};

describe('tolerateTranslatedPage', () => {
  const { removeChild, insertBefore } = Node.prototype;

  beforeEach(() => tolerateTranslatedPage());
  afterEach(() => {
    cleanup();
    Object.assign(Node.prototype, { removeChild, insertBefore });
    vi.restoreAllMocks();
  });

  it('survives removing a text the browser translated', () => {
    const { container, rerender } = render(<Status detail={false} isOn />);
    translate(container.querySelector('p')!.firstChild!, 'An');

    rerender(<Status detail={false} isOn={false} />);

    expect(screen.getByText('Status')).toBeInTheDocument();
  });

  it('still shows what is inserted before a translated text', () => {
    const { container, rerender } = render(<Status detail={false} isOn />);
    translate(container.querySelector('p')!.firstChild!, 'An');

    rerender(<Status detail isOn />);

    expect(screen.getByText('Detail')).toBeInTheDocument();
  });

  it('leaves the order and removal of untranslated content alone', () => {
    const { container, rerender } = render(<Status detail={false} isOn />);
    rerender(<Status detail isOn />);
    expect(container).toHaveTextContent('DetailOnStatus');
    rerender(<Status detail={false} isOn={false} />);
    expect(container.querySelector('p')).toHaveTextContent(/^Status$/);
  });
});
