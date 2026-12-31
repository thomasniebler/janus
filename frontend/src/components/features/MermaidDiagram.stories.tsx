import type { Meta, StoryObj } from '@storybook/react';
import { expect, within } from 'storybook/test';
import { MermaidDiagram } from './MermaidDiagram';

const meta = {
  title: 'Features/MermaidDiagram',
  component: MermaidDiagram,
} satisfies Meta<typeof MermaidDiagram>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Flowchart: Story = {
  args: { source: 'flowchart LR\n    GMAIL[Gmail] --> MAIL[Emails page]' },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByTestId('diagram')).toBeVisible();
  },
};

export const Sequence: Story = {
  args: { source: 'sequenceDiagram\n    actor You\n    participant J as Janus\n    You->>J: Click Connect' },
};

/** A source Mermaid cannot read stays visible as text. */
export const CannotBeDrawn: Story = {
  args: { source: 'flowchart LR\n    A[Unclosed --> B' },
};
