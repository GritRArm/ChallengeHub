/** File: uid.ts
 *  What: a random id for idempotency keys (chat client_msg_id, commit idem).
 *  Why:  crypto.randomUUID exists only on HTTPS or localhost; the hub runs on plain HTTP on the LAN (S-14), where
 *        it is missing and every chat send failed with "crypto.randomUUID is not a function". getRandomValues works
 *        on any origin, so the fallback builds the same version-4 UUID from it.
 */
export function uid(): string {
  const c = globalThis.crypto;
  if (typeof c?.randomUUID === 'function') return c.randomUUID();
  const b = c.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;                       // version 4
  b[8] = (b[8] & 0x3f) | 0x80;                       // variant 10xx
  const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}
