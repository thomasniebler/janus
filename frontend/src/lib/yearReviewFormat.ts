/** Wording shared by the Year in Review and the wrapped year. */

export const plural = (count: number, noun: string): string =>
  `${count.toLocaleString()} ${noun}${count === 1 ? '' : 's'}`;

export const monthName = (month: number, style: 'short' | 'long' | 'narrow'): string =>
  new Date(2000, month - 1, 1).toLocaleDateString(undefined, { month: style });

/** ISO weekday (Monday is 1); 3 January 2000 was a Monday. */
export const weekdayName = (weekday: number): string =>
  new Date(2000, 0, 2 + weekday).toLocaleDateString(undefined, { weekday: 'long' });
