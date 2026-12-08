import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: './src/test/jsdomEnvironment.ts',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    // Tests mock `fetch`; this only satisfies `api/config.ts`, so they don't depend on a local `.env`.
    env: { VITE_API_BASE_URL: 'http://localhost:8000' },
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
});
