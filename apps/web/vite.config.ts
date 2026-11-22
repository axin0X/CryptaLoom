import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// The dev server binds to loopback only: CryptaLoom must not be reachable
// from the network unless the user explicitly configures it (PROJECT_PLAN §11.1).
// `/api` is proxied to `cryptaloom serve` so the UI talks to the real local
// service in development instead of a mock.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8765',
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
