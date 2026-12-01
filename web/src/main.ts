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

async function start() {
  await Promise.all([initApi(), loadTexts()]);
  initTips();
  mount(App, { target: document.getElementById('app')! });
}
// O-32: static/boot.js found an old browser and already shows the "not supported" page
if (!(window as unknown as { CHUB_UNSUPPORTED?: boolean }).CHUB_UNSUPPORTED) void start();
