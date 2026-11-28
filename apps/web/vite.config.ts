import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';
import pkg from './package.json' with { type: 'json' };

// The UI version marker is injected from the package version at build time so
// the desktop shell can reject a stale `dist/` instead of loading a workbench
// that belongs to a different release.
const UI_VERSION = pkg.version;

// The dev server binds to loopback only: CryptaLoom must not be reachable
// from the network unless the user explicitly configures it.
// `/api` is proxied to `cryptaloom serve` so the UI talks to the real local
// service in development instead of a mock. The E2E runner pins the fixture
// port through CRYPTALOOM_E2E_PORT so the proxy follows the isolated backend
// instead of a developer's real service on 8765.
const API_PORT = process.env.CRYPTALOOM_E2E_PORT ?? '8765';

export default defineConfig({
  plugins: [
    react(),
    {
      name: 'cryptaloom-ui-version',
      transformIndexHtml(html: string) {
        return html.replace(
          '<meta name="cryptaloom-ui" content="1" />',
          `<meta name="cryptaloom-ui" content="1" />\n    <meta name="cryptaloom-ui-version" content="${UI_VERSION}" />`,
        );
      },
    },
  ],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${API_PORT}`,
        changeOrigin: false,
      },
    },
  },
  preview: {
    host: '127.0.0.1',
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
  },
});
