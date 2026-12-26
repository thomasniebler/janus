import type { Decorator } from '@storybook/react';

/** Renders a story on the UIv4 ground: the shell's tokens and variants key off `.ui-v4`. */
export const withOwlShell = (groundClass = 'bg-v4-sheet'): Decorator => (Story) => (
  <div className={`ui-v4 p-6 font-owl text-v4-ink ${groundClass}`}>
    <Story />
  </div>
);
