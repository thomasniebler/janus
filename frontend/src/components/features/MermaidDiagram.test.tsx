import { render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { UIVersionContext, type UIVersion } from '../../contexts/uiVersion';
import { MermaidDiagram } from './MermaidDiagram';

const mermaid = vi.hoisted(() => ({ initialize: vi.fn(), render: vi.fn() }));
vi.mock('mermaid', () => ({ default: mermaid }));

const inShell = (uiVersion: UIVersion, source: string) => (
  <UIVersionContext.Provider
    value={{ uiVersion, preferredUIVersion: uiVersion, isOverridden: false, setUIVersion: () => {} }}
  >
    <MermaidDiagram source={source} />
  </UIVersionContext.Provider>
);

describe('MermaidDiagram', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mermaid.render.mockImplementation(async (_id: string, source: string) => ({
      svg: `<svg><text>drawn ${source}</text></svg>`,
    }));
  });

  it('shows the source first and then the drawing, in strict mode', async () => {
    render(<MermaidDiagram source="flowchart LR" />);
    expect(screen.getByText('flowchart LR')).toBeInTheDocument();

    expect(await screen.findByText('drawn flowchart LR')).toBeInTheDocument();
    expect(screen.queryByText('flowchart LR')).not.toBeInTheDocument();
    expect(mermaid.initialize).toHaveBeenCalledWith(expect.objectContaining({ securityLevel: 'strict' }));
  });

  it('keeps the source visible when it cannot be drawn', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    mermaid.render.mockRejectedValue(new Error('Parse error'));
    render(<MermaidDiagram source="not a diagram" />);

    await waitFor(() => expect(warn).toHaveBeenCalled());
    expect(screen.getByText('not a diagram')).toBeInTheDocument();
    expect(screen.queryByTestId('diagram')).not.toBeInTheDocument();
    warn.mockRestore();
  });

  it('draws again in the colours of the shell when the shell changes', async () => {
    const { rerender } = render(inShell('v5', 'a'));
    await screen.findByText('drawn a');
    expect(mermaid.initialize).toHaveBeenLastCalledWith(expect.objectContaining({ theme: 'dark' }));

    rerender(inShell('v4', 'a'));
    await waitFor(() =>
      expect(mermaid.initialize).toHaveBeenLastCalledWith(expect.objectContaining({ theme: 'default' })),
    );
  });
});
