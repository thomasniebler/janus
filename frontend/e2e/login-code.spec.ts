import { createHmac } from 'node:crypto';

import { expect, test } from './fixtures';
import { api } from './helpers';

const BASE32 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';

/** What an authenticator app shows for `secret` right now (RFC 6238: SHA-1, 30 seconds, six digits). */
const codeFromTheApp = (secret: string): string => {
  let bits = '';
  for (const char of secret.replace(/=+$/, '')) {
    bits += BASE32.indexOf(char).toString(2).padStart(5, '0');
  }
  const key = Buffer.from((bits.match(/.{8}/g) ?? []).map((byte) => parseInt(byte, 2)));
  const step = Buffer.alloc(8);
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const digest = createHmac('sha1', key).update(step).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, '0');
};

/**
 * The second step at sign-in: set up in Settings with a code computed as an authenticator app would, then
 * asked for after the password, where a recovery code works once.
 */
test.describe('Login code', () => {
  test.use({ asThrowawayUser: true });

  test('is set up in Settings and then asked for after the password', async ({ page, account }) => {
    await page.goto('/settings?tab=security');
    await page.getByLabel('Your password').fill(account.password);
    await page.getByRole('button', { name: 'Set up a login code' }).click();

    await expect(page.getByRole('link', { name: 'Open in my authenticator app' })).toHaveAttribute(
      'href',
      new RegExp(`^otpauth://totp/Janus%3A${account.username}\\?secret=`)
    );
    const secret = (await page.locator('code').filter({ hasText: /^[A-Z2-7]{32}$/ }).textContent()) ?? '';
    await page.getByLabel('Code from the app', { exact: true }).fill(codeFromTheApp(secret));
    await page.getByRole('button', { name: 'Switch the login code on' }).click();

    const recovery = page.getByRole('list', { name: 'Recovery codes' }).getByRole('listitem');
    await expect(recovery).toHaveCount(8);
    const recoveryCode = (await recovery.first().textContent()) ?? '';
    await page.getByRole('button', { name: 'I saved them' }).click();
    await expect(page.getByText('You have 8 recovery codes left.')).toBeVisible();

    // Signed out, the password alone no longer opens the account.
    await api(page, 'post', '/api/auth/logout');
    await page.goto('/login');
    await page.getByLabel('Username').fill(account.username);
    await page.getByLabel('Password').fill(account.password);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await expect(page.getByLabel('Login code')).toBeVisible();
    await expect(page).toHaveURL(/\/login$/);

    await page.getByLabel('Login code').fill('000000');
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await expect(page.getByText('That code is not right. Codes change every 30 seconds.')).toBeVisible();

    // A recovery code works in place of the app, once.
    await page.getByLabel('Login code').fill(recoveryCode);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await expect(page).toHaveURL(/\/chat$/);

    await page.goto('/settings?tab=security');
    await expect(page.getByText('You have 7 recovery codes left.')).toBeVisible();
  });
});
