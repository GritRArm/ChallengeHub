import { defineConfig, type Plugin } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { renameSync, existsSync, readFileSync } from 'node:fs';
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

/** O-45: the hub version (hub/__init__.py VERSION) is baked into the bundle; a different server version reloads the page. */
const verFile = resolve(import.meta.dirname, '../hub/__init__.py');
const hubVersion = process.env.CHUB_VERSION
  ?? (existsSync(verFile) ? /VERSION\s*=\s*"([^"]+)"/.exec(readFileSync(verFile, 'utf8'))?.[1] : undefined) ?? '';

export default defineConfig({
  base: '/static/app/',
  define: { __CHUB_VERSION__: JSON.stringify(hubVersion) },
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
