import { describe, expect, it } from 'vitest';
import { base64UrlToBytes, detectSupport, deviceName } from './webPush';

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Version/18.1 Mobile Safari';
const IPAD_AS_MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.1 Safari/605.1.15';
const CHROME_LINUX = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36';

const env = (overrides: Partial<Parameters<typeof detectSupport>[0]> = {}) => ({
  userAgent: CHROME_LINUX,
  maxTouchPoints: 0,
  standalone: false,
  hasServiceWorker: true,
  hasPushManager: true,
  hasNotification: true,
  secure: true,
  ...overrides,
});

describe('detectSupport', () => {
  it('is ready when the browser has every push API on a secure page', () => {
    expect(detectSupport(env())).toBe('ready');
  });

  it('asks an iPhone or iPad browser tab to install the app first', () => {
    const tab = {
      hasPushManager: false,
      hasNotification: false,
      maxTouchPoints: 5,
    };
    expect(detectSupport(env({ ...tab, userAgent: IPHONE }))).toBe('needs-install');
    expect(detectSupport(env({ ...tab, userAgent: IPAD_AS_MAC }))).toBe('needs-install');
  });

  it('is ready in an installed iPhone web app, and unsupported there on an iOS without Web Push', () => {
    expect(detectSupport(env({ userAgent: IPHONE, standalone: true }))).toBe('ready');
    expect(
      detectSupport(
        env({
          userAgent: IPHONE,
          standalone: true,
          hasPushManager: false,
          hasNotification: false,
        }),
      ),
    ).toBe('unsupported');
  });

  it('is unsupported without HTTPS or without the push APIs on other devices', () => {
    expect(detectSupport(env({ secure: false }))).toBe('unsupported');
    expect(detectSupport(env({ secure: false, userAgent: IPHONE, hasPushManager: false }))).toBe('unsupported');
    expect(detectSupport(env({ hasPushManager: false }))).toBe('unsupported');
    // A real Mac has no touch screen, so it is not mistaken for an iPad.
    expect(detectSupport(env({ userAgent: IPAD_AS_MAC, hasPushManager: false }))).toBe('unsupported');
  });
});

describe('deviceName', () => {
  it('names the device from the user agent', () => {
    expect(deviceName({ userAgent: IPHONE, maxTouchPoints: 5 })).toBe('iPhone');
    expect(deviceName({ userAgent: IPAD_AS_MAC, maxTouchPoints: 5 })).toBe('iPad');
    expect(deviceName({ userAgent: IPAD_AS_MAC, maxTouchPoints: 0 })).toBe('Mac');
    expect(deviceName({ userAgent: CHROME_LINUX, maxTouchPoints: 0 })).toBe('Linux PC');
    expect(deviceName({ userAgent: 'something else', maxTouchPoints: 0 })).toBe('Browser');
  });
});

describe('base64UrlToBytes', () => {
  it('decodes unpadded base64url, including the URL-safe characters', () => {
    expect(Array.from(base64UrlToBytes('-_8'))).toEqual([251, 255]);
    expect(Array.from(base64UrlToBytes('AQID'))).toEqual([1, 2, 3]);
  });
});
