import type { Meta, StoryObj } from '@storybook/react';

import { Owl } from './Owl';
import { SecretOwlScene } from './SecretOwlScene';

const owl = { x: 700, y: 20, width: 128 };
const beak = { x: 400, y: 120 };

const meta = {
  title: 'UI/SecretOwlScene',
  component: SecretOwlScene,
  args: { scene: { act: 'hoot', beak }, flyingOwl: <Owl mood="alert" className="block w-full" /> },
} satisfies Meta<typeof SecretOwlScene>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Hoot: Story = {};
export const Goodbye: Story = { args: { scene: { act: 'goodbye', beak } } };
export const Fluff: Story = { args: { scene: { act: 'fluff', beak } } };
export const MouseHunt: Story = {
  args: { scene: { act: 'hunt', prey: { kind: 'mouse' }, start: { x: 600, y: 260 }, owl, wing: '#3b1b4d' } },
};
export const WordHunt: Story = {
  args: {
    scene: {
      act: 'hunt',
      prey: { kind: 'word', word: { text: 'Briefing', x: 560, y: 260, color: '#b3541e', fontFamily: 'sans-serif', fontSize: '22px' } },
      start: { x: 560, y: 260 },
      owl,
      wing: '#3b1b4d',
    },
  },
};
