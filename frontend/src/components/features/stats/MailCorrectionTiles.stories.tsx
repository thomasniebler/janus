import type { Meta, StoryObj } from '@storybook/react';
import { MailCorrectionTiles } from './MailCorrectionTiles';
import { makeStatsSample } from './statsFixtures';

const mail = makeStatsSample(14).mail;

const meta = { title: 'Features/Stats/MailCorrectionTiles', component: MailCorrectionTiles } satisfies Meta<typeof MailCorrectionTiles>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Some mail was moved away from important and one was missed. */
export const Populated: Story = { args: { mail } };

/** No mail was marked important in the range, so there is nothing to divide by. */
export const NoImportantMail: Story = {
  args: {
    mail: { ...mail, corrections: { corrected: 0, shown_as_important: 0, wrongly_shown: 0, missed: 0, shown_rightly_rate: null, found_rate: null } },
  },
};

/** The user corrected nothing: everything counts as sorted right. */
export const NeverCorrected: Story = {
  args: {
    mail: { ...mail, corrections: { corrected: 0, shown_as_important: 12, wrongly_shown: 0, missed: 0, shown_rightly_rate: 1, found_rate: 1 } },
  },
};
