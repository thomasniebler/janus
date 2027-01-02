import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { MailCorrectionTiles } from './MailCorrectionTiles';
import { makeStatsSample } from './statsFixtures';

const mail = makeStatsSample(7).mail;

describe('MailCorrectionTiles', () => {
  it('shows what the user kept and what Janus found, and says it is the best case', () => {
    render(<MailCorrectionTiles mail={mail} />);

    expect(screen.getByTestId('stat-Important mail you kept')).toHaveTextContent('36 of 40');
    expect(screen.getByTestId('stat-Important mail you kept')).toHaveTextContent('90% of what Janus marked important · 4 you moved away');
    expect(screen.getByTestId('stat-Important mail Janus found')).toHaveTextContent('36 of 37');
    expect(screen.getByTestId('stat-Important mail Janus found')).toHaveTextContent('97% · 1 you had to mark important yourself');
    expect(screen.getByTestId('mail-corrections')).toHaveTextContent('Read from your 5 corrections in this time.');
  });

  it('says so when no mail was marked important', () => {
    render(
      <MailCorrectionTiles
        mail={{ ...mail, corrections: { corrected: 0, shown_as_important: 0, wrongly_shown: 0, missed: 0, shown_rightly_rate: null, found_rate: null } }}
      />,
    );

    expect(screen.getByTestId('stat-Important mail you kept')).toHaveTextContent('None shown');
    expect(screen.getByTestId('stat-Important mail Janus found')).toHaveTextContent('None yet');
  });

  it('counts one correction in the singular', () => {
    render(
      <MailCorrectionTiles
        mail={{ ...mail, corrections: { corrected: 1, shown_as_important: 3, wrongly_shown: 0, missed: 1, shown_rightly_rate: 1, found_rate: 0.75 } }}
      />,
    );

    expect(screen.getByTestId('mail-corrections')).toHaveTextContent('Read from your 1 correction in this time.');
    expect(screen.getByTestId('stat-Important mail Janus found')).toHaveTextContent('3 of 4');
  });
});
