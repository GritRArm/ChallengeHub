// Builds web/src/views/chat/emoji-data.json from the MIT-licensed `emojibase-data` dev dependency.
// Run by hand after upgrading emojibase-data:  node scripts/build-emoji.mjs
// Output: { groups: [key...], e: [[emoji, name, "keyword keyword", groupIndex], ...] } in picker order.
// Emoji newer than the bundled Noto Color Emoji font (Emoji 16.0, font v2.047) are left out, so no empty boxes appear.
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const dir = join(here, '..', 'node_modules', 'emojibase-data', 'en');
const data = JSON.parse(readFileSync(join(dir, 'data.json'), 'utf8'));
const msgs = JSON.parse(readFileSync(join(dir, 'messages.json'), 'utf8'));
const FONT_EMOJI_VERSION = 16;
const wanted = ['smileys-emotion', 'people-body', 'animals-nature', 'food-drink', 'travel-places', 'activities', 'objects', 'symbols', 'flags'];
const keyOf = new Map(msgs.groups.map((g) => [g.order, g.key]));
const items = data
  .filter((d) => typeof d.group === 'number' && wanted.includes(keyOf.get(d.group)) && d.version <= FONT_EMOJI_VERSION && d.emoji)
  .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
  .map((d) => [d.emoji, d.label, (d.tags ?? []).join(' '), wanted.indexOf(keyOf.get(d.group))]);
writeFileSync(join(here, '..', 'src', 'views', 'chat', 'emoji-data.json'), JSON.stringify({ groups: wanted, e: items }));
console.log(`${items.length} emoji written`);
