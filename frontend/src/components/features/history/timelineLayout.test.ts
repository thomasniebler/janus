import { describe, expect, it } from 'vitest';

import { TIMELINE_NOW, timelineTopic, timelineTopics } from './historyFixtures';
import { byMonth, layoutTimeline, ticks } from './timelineLayout';

const all = { decisions: true, openOnly: false };

describe('layoutTimeline', () => {
  it('groups the topics as open, finished and faded, each bar where its time is', () => {
    const groups = layoutTimeline(timelineTopics, 90, TIMELINE_NOW, all);
    expect(groups.map((group) => [group.name, group.bars.map((bar) => bar.topic.title)])).toEqual([
      ['Still open', ['Summer trip to Norway']],
      ['Finished, still in memory', ['Winter tyres']],
      ['Faded, searchable', ['Plumber invoice']],
    ]);
    const [open] = groups[0].bars;
    expect(open.left + open.width).toBeCloseTo(100); // an open topic runs until now
    expect(open.left).toBeCloseTo(((90 - 34) / 90) * 100, 0);
    expect(open.marks.map((mark) => Math.round(mark.at))).toEqual([67, 87]);
  });

  it('keeps a topic that began before the range inside it, and a short one wide enough to press', () => {
    const old = timelineTopic({ started_at: '2026-01-01T00:00:00Z' });
    const short = timelineTopic({ key: 'x', started_at: '2026-12-30T07:00:00Z' });
    const [{ bars }] = layoutTimeline([old, short], 30, TIMELINE_NOW, all);
    expect(bars[0].left).toBe(0);
    expect(bars[0].width).toBe(100);
    expect(bars[1].width).toBeGreaterThan(1);
    expect(bars[1].left + bars[1].width).toBeLessThanOrEqual(100);
  });

  it('leaves out the decisions and the finished topics when asked', () => {
    const groups = layoutTimeline(timelineTopics, 90, TIMELINE_NOW, { decisions: false, openOnly: true });
    expect(groups).toHaveLength(1);
    expect(groups[0].bars[0].marks).toEqual([]);
  });
});

describe('ticks', () => {
  it('marks the first of each month, and weeks in a short range', () => {
    const months = ticks(90, TIMELINE_NOW);
    expect(months).toHaveLength(2);
    expect(months[0].at).toBeLessThan(months[1].at);
    expect(ticks(30, TIMELINE_NOW)).toHaveLength(4);
    expect(ticks(365, TIMELINE_NOW).length).toBeGreaterThanOrEqual(11);
  });
});

describe('byMonth', () => {
  it('lists open topics first, then the others by the month they ended in', () => {
    const groups = byMonth(timelineTopics, all);
    expect(groups.map((group) => group.topics.map((topic) => topic.title))).toEqual([['Summer trip to Norway'], ['Winter tyres'], ['Plumber invoice']]);
    expect(groups[0].name).toBe('Still open');
    expect(byMonth(timelineTopics, { decisions: true, openOnly: true })).toHaveLength(1);
  });
});
