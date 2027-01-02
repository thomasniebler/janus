import type { Meta, StoryObj } from '@storybook/react';

import { loginCodeKey } from '../../lib/loginCodeApi';
import { withQueryData } from '../../test/storybookQueryClient';
import { LoginCodeCard } from './LoginCodeCard';

const meta = {
  title: 'Features/Settings/LoginCodeCard',
  component: LoginCodeCard,
} satisfies Meta<typeof LoginCodeCard>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Sign-in asks only for the password: the card offers the setup. The steps after it are in the component test. */
export const Off: Story = { decorators: [withQueryData((client) => client.setQueryData(loginCodeKey, { enabled: false, recovery_codes_left: 0 }))] };

/** The code is on, with recovery codes left. */
export const On: Story = { decorators: [withQueryData((client) => client.setQueryData(loginCodeKey, { enabled: true, recovery_codes_left: 8 }))] };

/** The last recovery code: the count is said in the singular. */
export const OneRecoveryCodeLeft: Story = {
  decorators: [withQueryData((client) => client.setQueryData(loginCodeKey, { enabled: true, recovery_codes_left: 1 }))],
};
