import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';

import { ShellRail } from './ShellRail';
import { ShellRailsContext } from './shellRailsContext';

const Frame = ({ withRail }: { withRail: boolean }) => {
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  return (
    <ShellRailsContext.Provider value={{ left: withRail ? slot : null, right: null }}>
      <div className="ui-v2 flex min-h-48 bg-v2-bg text-v2-text">
        <aside ref={setSlot} aria-label="Left sidebar" className="w-[220px] border-r border-v2-border p-3" />
        <main className="flex-1 p-4">
          <ShellRail side="left" fallback={<p>No sidebar here, so the list renders inline.</p>}>
            <p>The list lives in the left sidebar.</p>
          </ShellRail>
        </main>
      </div>
    </ShellRailsContext.Provider>
  );
};

const meta = {
  title: 'LayoutV2/ShellRail',
  component: Frame,
} satisfies Meta<typeof Frame>;

export default meta;

type Story = StoryObj<typeof meta>;

export const InSidebar: Story = { args: { withRail: true } };

export const InlineFallback: Story = { args: { withRail: false } };
