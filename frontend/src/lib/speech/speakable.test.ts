import { describe, expect, it } from 'vitest';

import { pickVoice } from './browserSpeech';
import { takeSentences, toSpeakableText } from './speakable';

describe('toSpeakableText', () => {
  it('reads markdown as plain sentences', () => {
    expect(toSpeakableText('## Today\n\n- **Standup** at 9\n- Lunch with [Ana](https://x.example)')).toBe(
      'Today Standup at 9 Lunch with Ana'
    );
  });

  it('drops code blocks, images, URLs and emoji but keeps inline code text', () => {
    expect(
      toSpeakableText('Run `task test` 🎉 then see https://example.com\n```bash\nrm -rf /\n```\n![chart](a.png) Done.')
    ).toBe('Run task test then see Done.');
  });

  it('reads a table row by row', () => {
    expect(toSpeakableText('| Day | Event |\n| --- | --- |\n| Mon | Gym |')).toBe('Day, Event. Mon, Gym.');
  });

  it('keeps the stopped note readable', () => {
    expect(toSpeakableText('Part one.\n\n_Stopped._')).toBe('Part one. Stopped.');
  });
});

describe('takeSentences', () => {
  it('returns only complete sentences while the reply streams', () => {
    const text = 'First one. Second one! Third is still';
    const { sentences, consumed } = takeSentences(text, false);
    expect(sentences).toEqual(['First one. ', 'Second one! ']);
    expect(text.slice(consumed)).toBe('Third is still');
  });

  it('takes everything once the reply ended', () => {
    expect(takeSentences('Third is still going', true)).toEqual({ sentences: ['Third is still going'], consumed: 20 });
    expect(takeSentences('   ', true).sentences).toEqual([]);
  });

  it('cuts at paragraph and list breaks', () => {
    expect(takeSentences('Plans\n\n- one\n- two', false).sentences).toEqual(['Plans\n\n', '- one\n']);
  });

  it('never cuts inside a code fence', () => {
    const text = 'Here:\n\n```\na. b. c.\n';
    const { sentences, consumed } = takeSentences(text, false);
    expect(sentences).toEqual(['Here:\n\n']);
    expect(text.slice(consumed)).toBe('```\na. b. c.\n');
  });
});

describe('pickVoice', () => {
  const voice = (name: string, lang: string, isDefault = false) =>
    ({ name, lang, default: isDefault, localService: true, voiceURI: name }) as SpeechSynthesisVoice;

  it('prefers the same region, then a natural-sounding voice', () => {
    const voices = [voice('Anna', 'de-DE', true), voice('Google Deutsch', 'de-DE'), voice('Daniel', 'en-GB')];
    expect(pickVoice(voices, 'de-DE')?.name).toBe('Google Deutsch');
    expect(pickVoice(voices, 'de-AT')?.name).toBe('Google Deutsch');
    expect(pickVoice(voices, 'fr-FR')).toBeNull();
  });
});
