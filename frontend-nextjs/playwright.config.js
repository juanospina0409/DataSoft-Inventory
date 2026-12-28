const { defineConfig } = require('@playwright/test');

// The three services must be running (docker compose up). These tests create and delete
// data and accounts, so they only run against a local environment.
module.exports = defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: 'http://localhost:3000',
    locale: 'es-CO',
    trace: 'retain-on-failure',
  },
});
