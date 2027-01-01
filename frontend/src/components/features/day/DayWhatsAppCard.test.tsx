import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { whatsappMessage } from './dayFixtures';
import { DayWhatsAppCard } from './DayWhatsAppCard';

describe('DayWhatsAppCard', () => {
  it('is absent while there are no messages', () => {
    const { container } = render(<DayWhatsAppCard messages={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('names the sender of each message, and "You" for your own', () => {
    render(
      <DayWhatsAppCard
        messages={[
          whatsappMessage(1, 'Standup moved to 10:15', { sender_display_name: 'Grace Hopper', priority: 'important' }),
          whatsappMessage(2, 'Yes, 3pm works.', { direction: 'outgoing' }),
          whatsappMessage(3, 'Hello', { sender_display_name: null, sender_identifier: '+49 151 0000002' }),
        ]}
      />
    );

    const rows = within(screen.getByRole('region', { name: 'WhatsApp' })).getAllByRole('listitem');
    expect(rows[0]).toHaveTextContent('Grace Hopper');
    expect(rows[0]).toHaveTextContent('important');
    expect(rows[0]).toHaveTextContent('Standup moved to 10:15');
    expect(rows[1]).toHaveTextContent('You');
    expect(rows[1]).not.toHaveTextContent('important');
    expect(rows[2]).toHaveTextContent('+49 151 0000002');
  });
});
