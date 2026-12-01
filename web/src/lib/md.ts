/** File: md.ts
 *  What: a tiny, safe Markdown reader for challenge specs: headings, paragraphs, bullet and numbered lists, code
 *        blocks, **bold**, *italic* and `code`. It returns plain data (never HTML), so nothing can inject markup.
 *  API data: none (text of challenge.spec_md).
 */
export type Inline = { k: 'text' | 'b' | 'i' | 'c'; v: string };
export type Block =
  | { t: 'h'; level: number; inline: Inline[] }
  | { t: 'p'; inline: Inline[] }
  | { t: 'ul' | 'ol'; items: Inline[][] }
  | { t: 'code'; text: string };

export function inline(s: string): Inline[] {
  const out: Inline[] = [];
  const re = /\*\*(.+?)\*\*|`([^`]+)`|\*(.+?)\*|_(.+?)_/g;
  let last = 0, m: RegExpExecArray | null;
  while ((m = re.exec(s))) {
    if (m.index > last) out.push({ k: 'text', v: s.slice(last, m.index) });
    out.push(m[1] ? { k: 'b', v: m[1] } : m[2] ? { k: 'c', v: m[2] } : { k: 'i', v: m[3] ?? m[4] });
    last = m.index + m[0].length;
  }
  if (last < s.length) out.push({ k: 'text', v: s.slice(last) });
  return out;
}

export function parseMd(src: string): Block[] {
  const lines = src.replace(/\r\n?/g, '\n').split('\n');
  const out: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (!l.trim()) { i++; continue; }
    if (l.startsWith('```')) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !lines[i].startsWith('```')) buf.push(lines[i++]);
      i++;
      out.push({ t: 'code', text: buf.join('\n') });
      continue;
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(l);
    if (h) { out.push({ t: 'h', level: h[1].length, inline: inline(h[2]) }); i++; continue; }
    const ul = /^\s*[-*]\s+(.*)$/.exec(l);
    const ol = /^\s*\d+[.)]\s+(.*)$/.exec(l);
    if (ul || ol) {
      const kind = ul ? 'ul' : 'ol';
      const items: Inline[][] = [];
      while (i < lines.length) {
        const m = kind === 'ul' ? /^\s*[-*]\s+(.*)$/.exec(lines[i]) : /^\s*\d+[.)]\s+(.*)$/.exec(lines[i]);
        if (!m) break;
        items.push(inline(m[1]));
        i++;
      }
      out.push({ t: kind, items });
      continue;
    }
    const buf: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\s*[-*]\s|\s*\d+[.)]\s|```)/.test(lines[i])) buf.push(lines[i++]);
    out.push({ t: 'p', inline: inline(buf.join(' ')) });
  }
  return out;
}
