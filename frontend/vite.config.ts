import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// `npm run build` -> dist/, served by FastAPI at http://127.0.0.1:8000/ (the real app).
// `npm run build:demo` -> dist-demo/, the read-only sample-data demo for GitHub Pages,
// which serves the site under /<repository-name>/.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  base: mode === 'demo' ? '/sme-cloud-backup/' : '/',
  build: { outDir: mode === 'demo' ? 'dist-demo' : 'dist' },
  server: { host: '127.0.0.1', port: 5173, proxy: { '/api': 'http://127.0.0.1:8000' } },
}));
