import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withOwlShell } from '../../../test/storybookOwlShell';
import { ImportantMail } from './ImportantMail';
import { email } from './nowFixtures';

const meta = {
  title: 'Features/Now/ImportantMail',
  component: ImportantMail,
  args: { emails: [email(1, 'Anna Berg', 'Contract by Wednesday'), email(2, 'Kita Sonnenhof', 'Parents’ evening moved')], isError: false },
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>, withOwlShell()],
} satisfies Meta<typeof ImportantMail>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Empty: Story = { args: { emails: [] } };
export const LoadFailed: Story = { args: { emails: undefined, isError: true } };
