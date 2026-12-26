import { defineConfig, devices } from '@playwright/test';

const PORT = 1421;

/** Runs the built sidebar in a browser; `e2e/shell.ts` stands in for the Rust side. */
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  reporter: 'list',
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: 'retain-on-failure',
  },
  projects: [
    // The sidebar's size on Hyprland.
    { name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 440, height: 1000 }, locale: 'de-DE', timezoneId: 'Europe/Berlin' } },
  ],
  webServer: {
    command: `npm run build && npm run preview -- --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: false,
  },
});
