import { afterEach, describe, expect, it, vi } from 'vitest';

import { prepareAttachment, toChatAttachments } from './chatAttachments';

const photo = (type: string, bytes = 10) => new File([new Uint8Array(bytes)], 'IMG_1.HEIC.jpeg', { type });

/** A browser that decodes any image to this size and draws JPEGs. */
const stubCanvas = (width: number, height: number) => {
  vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width, height, close: vi.fn() })));
  const drawImage = vi.fn();
  const context = { fillRect: vi.fn(), drawImage, fillStyle: '' };
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(context as unknown as null);
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done) => done(new Blob(['jpeg'], { type: 'image/jpeg' })));
  return drawImage;
};

describe('prepareAttachment', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('draws a photo anew at a size models use, which drops what the camera wrote into it', async () => {
    const drawImage = stubCanvas(4000, 3000);
    const prepared = await prepareAttachment(photo('image/jpeg'));
    expect(prepared).toMatchObject({ name: 'IMG_1.HEIC.jpg', type: 'image/jpeg' });
    expect(drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 2048, 1536);
  });

  it('keeps a small screenshot sharp but shrinks a large one', async () => {
    const screenshot = photo('image/png');
    stubCanvas(1200, 800);
    expect(await prepareAttachment(screenshot)).toBe(screenshot);
    expect((await prepareAttachment(photo('image/png', 3_000_001))).type).toBe('image/jpeg');
  });

  it('leaves documents, and images the browser cannot draw, to the server', async () => {
    const decode = vi.fn().mockRejectedValue(new Error('not decodable'));
    vi.stubGlobal('createImageBitmap', decode);
    const document = new File(['x'], 'a.pdf', { type: 'application/pdf' });
    expect(await prepareAttachment(document)).toBe(document);
    expect(decode).not.toHaveBeenCalled();
    const heic = photo('image/heic');
    expect(await prepareAttachment(heic)).toBe(heic);
  });
});

describe('toChatAttachments', () => {
  it('drops what is no attachment', () => {
    const file = { id: 'a', kind: 'image', name: 'a.png', mime_type: 'image/png', size_bytes: 1 };
    expect(toChatAttachments([file, { id: 'b' }, null])).toEqual([file]);
    expect(toChatAttachments(undefined)).toEqual([]);
  });
});
