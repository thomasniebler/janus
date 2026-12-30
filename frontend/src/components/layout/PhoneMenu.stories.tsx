import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { expect, fn, userEvent, within } from 'storybook/test';

import { withQueryData } from '../../test/storybookQueryClient';
import { coachesQueryKey } from '../features/coaches/coachQuestions';
import { conversationsQueryKey } from '../features/janusConversations';
import { waitingPeerQuestionsQueryKey } from '../features/peerQuestionCount';
import { suggestionCountsQueryKey } from '../features/suggestionCounts';
import { triggerProposalCountQueryKey } from '../features/triggers/triggerProposalCount';
import { PhoneMenu } from './PhoneMenu';

const onIdea = fn();

const waiting = (planner: number) =>
  withQueryData((queryClient) => {
    queryClient.setQueryData(conversationsQueryKey, []);
    queryClient.setQueryData(triggerProposalCountQueryKey, { open: 0 });
    queryClient.setQueryData(waitingPeerQuestionsQueryKey, 0);
    queryClient.setQueryData(coachesQueryKey, { coaches: [] });
    queryClient.setQueryData(suggestionCountsQueryKey, { planner, skills: planner, character: 0, wiki: 0, knowledge: 0 });
  });

const meta = {
  title: 'Layout/PhoneMenu',
  component: PhoneMenu,
  parameters: { layout: 'fullscreen', viewport: { defaultViewport: 'mobile1' } },
  decorators: [
    (Story) => (
      <MemoryRouter initialEntries={['/chat']}>
        <div className="relative w-96 p-1.5">
          <Story />
        </div>
      </MemoryRouter>
    ),
  ],
} satisfies Meta<typeof PhoneMenu>;

export default meta;
type Story = StoryObj<typeof meta>;

export const NothingWaits: Story = { decorators: [waiting(0)] };

/** The number on the button is what waits on the other pages. */
export const Open: Story = {
  decorators: [waiting(2)],
  args: {
    children: (rowClass) => (
      <button type="button" className={rowClass} onClick={onIdea}>
        Submit idea
      </button>
    ),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const button = canvas.getByRole('button', { name: 'Menu' });
    await expect(within(button).getByTestId('nav-badge')).toHaveTextContent('4');
    await userEvent.click(button);
    const nav = within(canvas.getByRole('navigation', { name: 'Primary' }));
    await expect(nav.getByRole('link', { name: /Chat/ })).toHaveAttribute('aria-current', 'page');
    await expect(nav.getByLabelText('2 suggestions for your day')).toBeInTheDocument();
  },
};
