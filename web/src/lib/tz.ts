/** File: tz.ts
 *  What: the time-zone note (O-48). Times on screen use the viewer's time zone; eval hours and the daily commit
 *        count follow the hub PC's zone. When the two differ, Control and Health name both, so "08:00-18:00" and an
 *        end time are not misread (found in the offline rehearsal: browser UTC+1, hub PC UTC).
 *  API data: the hub's zone name comes from GET /api/state (`timezone`).
 */
/** "GMT+1" style offset of a zone right now ('' when the browser cannot tell). */
export function zoneOffset(tz?: string): string {
  try {
    return new Intl.DateTimeFormat('en', { timeZone: tz, timeZoneName: 'shortOffset' }).formatToParts(new Date())
      .find((p) => p.type === 'timeZoneName')?.value ?? '';
  } catch { return ''; }
}

/** {mine, hub} for the note, or null when both zones give the same time now (or the hub zone is unknown). */
export function zoneDiff(hubTz: string | undefined | null): { mine: string; hub: string } | null {
  if (!hubTz) return null;
  const mine = zoneOffset(), hub = zoneOffset(hubTz);
  if (!mine || !hub || mine === hub) return null;
  return { mine, hub: `${hubTz} (${hub})` };
}
