import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, fn, userEvent, within } from 'storybook/test';

import { UIBlockList, UIBlockView } from './UIBlockView';
import {
  actionsBlock,
  barChartBlock,
  cardBlock,
  checklistBlock,
  doneMailBlock,
  imageBlock,
  invalidBlocks,
  keyValueBlock,
  lineChartBlock,
  mailBlock,
  pieChartBlock,
  repliesBlock,
  tableBlock,
} from './uiBlockFixtures';

/** The chat UI-block catalog (JAN-252), one story per component plus the invalid-payload fallback. */
const meta = {
  title: 'Features/UIBlocks',
  component: UIBlockView,
  decorators: [
    (Story) => (
      <MemoryRouter>
        <div className="max-w-md p-4">
          <Story />
        </div>
      </MemoryRouter>
    ),
  ],
  args: { onAction: fn(() => true) },
} satisfies Meta<typeof UIBlockView>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Card: Story = {
  args: { block: cardBlock },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText('Payment of <b>120 EUR</b> was due on Friday.')).toBeInTheDocument();
    await expect(canvas.getByRole('link', { name: /Pay online/ })).toHaveAttribute('rel', 'noopener noreferrer');
  },
};

export const Table: Story = { args: { block: tableBlock } };

export const BarChart: Story = { args: { block: barChartBlock } };

export const LineChart: Story = { args: { block: lineChartBlock } };

export const PieChart: Story = { args: { block: pieChartBlock } };

export const Checklist: Story = { args: { block: checklistBlock } };

export const KeyValue: Story = { args: { block: keyValueBlock } };

export const Actions: Story = {
  args: { block: actionsBlock },
  play: async ({ args, canvasElement }) => {
    const button = within(canvasElement).getByRole('button', { name: 'Snooze' });
    await userEvent.click(button);
    await expect(args.onAction).toHaveBeenCalledWith('Run "Snooze": call snooze_topic with {"topic_id":4}');
    await expect(button).toBeDisabled();
  },
};

/** A question with its likely answers; Skip is always there. */
export const Replies: Story = {
  args: { block: repliesBlock, questions: { onAnswer: fn(async () => true) } },
  play: async ({ args, canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Skip' }));
    await expect(args.questions?.onAnswer).toHaveBeenCalledWith(repliesBlock, null);
  },
};

export const RepliesAnswered: Story = {
  args: { block: repliesBlock, questions: { onAnswer: fn(async () => true), answers: { [repliesBlock.id]: 'Paid' } } },
};

export const RepliesSkipped: Story = {
  args: { block: repliesBlock, questions: { onAnswer: fn(async () => true), answers: { [repliesBlock.id]: null } } },
};

/** Janus had nothing to offer but the question. */
export const RepliesWithOnlySkip: Story = {
  args: { block: { ...repliesBlock, options: [] }, questions: { onAnswer: fn(async () => true) } },
};

export const RepliesFail: Story = {
  args: { block: repliesBlock, questions: { onAnswer: fn(async () => false) } },
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Paid' }));
    await expect(await within(canvasElement).findByRole('alert')).toBeInTheDocument();
  },
};

export const MailWithDraft: Story = {
  args: { block: mailBlock, questions: { onAnswer: fn(async () => true), onMail: fn(async () => null) } },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Edit' }));
    await userEvent.type(canvas.getByRole('textbox', { name: 'Your reply' }), ' Bye');
    await userEvent.click(canvas.getByRole('button', { name: 'Send reply' }));
    await expect(args.questions?.onMail).toHaveBeenCalledWith(mailBlock, `${mailBlock.draft} Bye`);
  },
};

export const MailSent: Story = {
  args: { block: mailBlock, questions: { onAnswer: fn(async () => true), answers: { [mailBlock.id]: mailBlock.draft } } },
};

export const MailSkipped: Story = {
  args: { block: mailBlock, questions: { onAnswer: fn(async () => true), answers: { [mailBlock.id]: null } } },
};

export const MailNotSent: Story = {
  args: {
    block: mailBlock,
    questions: { onAnswer: fn(async () => true), onMail: fn(async () => 'The outgoing mail server refused the login.') },
  },
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Send reply' }));
    await expect(await within(canvasElement).findByRole('alert')).toHaveTextContent('refused the login');
  },
};

export const MailWithoutDraft: Story = { args: { block: doneMailBlock } };

/** `/api/images/<id>` does not exist in Storybook, so this also shows the load-failure placeholder. */
export const Image: Story = { args: { block: imageBlock } };

export const ImageWithoutUrl: Story = { args: { block: { ...imageBlock, url: undefined } } };

export const InvalidFallback: Story = {
  args: { block: invalidBlocks.unknownType },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText('Could not render this block')).toBeInTheDocument();
  },
};

export const ExternalImageRefused: Story = { args: { block: invalidBlocks.externalImage } };

/** A whole reply's blocks, one of them invalid: the others still render. */
export const ReplyWithSeveralBlocks: Story = {
  args: { block: cardBlock },
  render: (args) => (
    <UIBlockList blocks={[cardBlock, tableBlock, invalidBlocks.futureVersion, actionsBlock]} onAction={args.onAction} />
  ),
};
