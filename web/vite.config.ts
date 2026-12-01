import { defineConfig, type Plugin } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { renameSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';

/** The hub serves static/index.html; Vite emits index.html next to the hashed assets, so move it up one level. */
function hoistIndex(): Plugin {
  return {
    name: 'hoist-index',
    apply: 'build',
    closeBundle() {
      const out = resolve(import.meta.dirname, '../static');
      const from = resolve(out, 'app/index.html');
      if (existsSync(from)) renameSync(from, resolve(out, 'index.html'));
    },
  };
}

export default defineConfig({
  base: '/static/app/',
  plugins: [svelte(), hoistIndex()],
  resolve: { alias: { $lib: resolve(import.meta.dirname, 'src/lib') } },
  build: {
    outDir: '../static/app',
    emptyOutDir: true,
    target: 'es2022',
    cssCodeSplit: true,
    reportCompressedSize: true,
    chunkSizeWarningLimit: 200,
  },
  server: { port: 5173 },
});
