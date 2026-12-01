# Fonts

Fonts are plain `.woff2` files in this folder. Two places control them, and neither needs a rebuild:

1. `fonts.css` (this folder) lists the available fonts. It is the only file with `@font-face` rules.
2. Each theme, `static/themes/<theme>/theme.css`, chooses which font to use, in a commented block at the top:

```css
--font-ui:      "Inter", system-ui, sans-serif;     /* body text, buttons */
--font-heading: "Inter", system-ui, sans-serif;     /* titles */
--font-mono:    ui-monospace, Menlo, monospace;     /* logs, commit ids */
--font-numbers: "Inter", system-ui, sans-serif;     /* scores, counters */
```
Text sizes are in the next block of the same file (`--text-s`, `--text-m`, `--text-l`, in pixels).

## Add a new font
1. Get a `.woff2` file whose licence allows bundling (SIL OFL fonts from Google Fonts are fine). Latin subset keeps it small.
2. Copy it into this folder, for example `my-font.woff2`.
3. In `fonts.css` copy one `@font-face` line and change the family name and file name:
   `@font-face{font-family:"My Font";src:url("/static/fonts/my-font.woff2") format("woff2");font-weight:100 900;font-display:swap}`
   (`font-weight:100 900` is for variable fonts. For a fixed-weight file use its weight, for example `400`.)
4. In a theme's `theme.css`, put the new name first: `--font-ui: "My Font", system-ui, sans-serif;`
5. Reload with Ctrl+F5. Unused fonts are never downloaded, so a long list in `fonts.css` costs nothing.
6. Add a line to `LICENSES.md` with the licence of the new font.
7. Run `python3 tests/ui/theme_check.py` to check the theme still passes.

For another alphabet (Cyrillic, Arabic, Hindi, CJK) add a second `@font-face` with the same `font-family` and a `unicode-range:` line; the browser picks the right file per character.

## Emoji font (chat)
`NotoColorEmoji.ttf` (SIL OFL 1.1, Emoji 16.0, about 10 MB) draws every emoji in messages, reactions and the emoji picker, so they
look the same on every school computer and work offline. `fonts.css` limits it with `unicode-range` to emoji characters, and the
browser downloads it only when a page shows an emoji. Chat screens list it after the theme font: `font-family: var(--font-ui), "Noto Color Emoji", …`.
To use another emoji font, replace the file (keep the name) or change the `src` in `fonts.css`. Licence details: `LICENSES.md`.
