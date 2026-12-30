const path = require('path');
const { loadEnvConfig } = require('@next/env');

// Cargar también las variables compartidas del .env en la raíz del proyecto.
loadEnvConfig(path.resolve(__dirname, '..'));

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Docker on Windows does not notify file changes, so Turbopack has to look for them
  watchOptions: process.env.WATCHPACK_POLLING ? { pollIntervalMs: 1000 } : undefined,
  headers: async () => [
    {
      source: '/:path*',
      headers: [
        // No other site can show the app inside a frame to trick the user into clicking
        { key: 'X-Frame-Options', value: 'DENY' },
        { key: 'X-Content-Type-Options', value: 'nosniff' },
        { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
      ],
    },
  ],
};

module.exports = nextConfig;
