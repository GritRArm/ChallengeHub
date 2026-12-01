import { client } from './client';
import type { Api } from './types';

const mockOn = (): boolean =>
  new URLSearchParams(location.search).get('mock') === '1' || !!(window as unknown as { CHUB_MOCK?: boolean }).CHUB_MOCK;

/** Swappable API: the real fetch client, or (preview and UI tests) the mock data layer, loaded on demand. */
export const api: Api = new Proxy({} as Api, {
  get(_, key: string) {
    const real = (target as Api) as unknown as Record<string, unknown>;
    return real[key];
  },
});
let target: Api = client;
export const isMock = mockOn();

export async function initApi(): Promise<void> {
  if (isMock) target = (await import('./mock')).mock;
}
