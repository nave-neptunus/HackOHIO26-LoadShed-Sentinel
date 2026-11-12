import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Served from '/' locally. The GitHub Pages demo build (VITE_STATIC_DEMO=1) is
// served from the project path; VITE_BASE overrides either default.
const PAGES_BASE = '/HackOHIO26-LoadShed-Sentinel/';
const base = process.env.VITE_BASE ?? (process.env.VITE_STATIC_DEMO === '1' ? PAGES_BASE : '/');

export default defineConfig({
  base,
  define: { __STATIC_DEMO__: JSON.stringify(process.env.VITE_STATIC_DEMO === '1') },
  plugins: [react()],
  // The Python engine worker is an ES module worker so it can dynamic-import Pyodide.
  worker: { format: 'es' },
  build: {
    rollupOptions: {
      output: {
        // Three.js ships independent core and renderer modules. Keep each cacheable
        // rather than folding both into the application entry chunk.
        manualChunks(id) {
          if (id.includes('/three/build/three.core.js')) return 'three-core';
          if (id.includes('/three/build/three.module.js')) return 'three-renderer';
          if (id.includes('/node_modules/react/') || id.includes('/node_modules/react-dom/')) return 'react';
        },
      },
    },
  },
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
