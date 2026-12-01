/** File: main.ts
 *  What: Entry point: picks the API (real or mock), loads the texts, starts the app.
 *  API data: lib/api and lib/i18n.
 */
import { mount } from 'svelte';
import './app.css';
import App from './App.svelte';
import { initApi } from './lib/api';
import { loadTexts } from './lib/i18n.svelte';
import { initTips } from './lib/tip';
import { preboot } from './lib/api/client';
import { initPrefetch } from './lib/prefetch';

async function start() {
  preboot();                                            // state, challenges and notifications are asked for in parallel with the texts
  await Promise.all([initApi(), loadTexts()]);
  initTips();
  mount(App, { target: document.getElementById('app')! });
  initPrefetch();                                       // idle downloads of the other screens; hover / focus / touch prefetch
}
// O-32: static/boot.js found an old browser and already shows the "not supported" page
if (!(window as unknown as { CHUB_UNSUPPORTED?: boolean }).CHUB_UNSUPPORTED) void start();
