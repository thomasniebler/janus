import type { Meta, StoryObj } from '@storybook/react';
import { Users } from 'lucide-react';

import { withQueryData } from '../../../test/storybookQueryClient';
import { FactGroupCard } from './FactGroupCard';
import { fact } from './factFixtures';

const meta = {
  title: 'Features/Memory/FactGroupCard',
  component: FactGroupCard,
  decorators: [withQueryData()],
  args: {
    id: 'people',
    label: 'People',
    icon: Users,
    facts: [fact(1, 'Lena is vegetarian', { detail: 'Since 2019' }), fact(2, 'The dentist is Dr. White')],
    emptyText: 'Nobody yet.',
    onForget: () => undefined,
  },
} satisfies Meta<typeof FactGroupCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const TwoFacts: Story = {};
export const MoreThanFit: Story = { args: { facts: Array.from({ length: 7 }, (_, i) => fact(i + 1, `Person ${i + 1} from the team`)) } };
export const Empty: Story = { args: { facts: [] } };
