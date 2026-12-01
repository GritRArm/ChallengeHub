# Bundled fonts

All fonts are licensed under the SIL Open Font License 1.1 (https://openfontlicense.org), free to bundle and redistribute.
Files are the Latin-subset variable woff2 builds from the npm `@fontsource-variable/*` packages (v5.3.0), which repackage
the upstream Google Fonts releases. Total size is about 240 KB; each theme loads only the files it needs.

| File | Family | Copyright / upstream | Used by |
|---|---|---|---|
| inter.woff2 | Inter | (c) 2016 The Inter Project Authors, github.com/rsms/inter | Midnight Glass, Ocean, Projector |
| space-grotesk.woff2 | Space Grotesk | (c) 2020 The Space Grotesk Project Authors, github.com/floriankarsten/space-grotesk | Aurora, Sunset Synth |
| manrope.woff2 | Manrope | (c) 2019 The Manrope Project Authors, github.com/sharanda/manrope | Forest |
| nunito.woff2 | Nunito | (c) 2014 The Nunito Project Authors, github.com/googlefonts/nunito | Sakura |
| jetbrains-mono.woff2 | JetBrains Mono | (c) 2020 The JetBrains Mono Project Authors, github.com/JetBrains/JetBrainsMono | Carbon, code and logs |
| newsreader.woff2 | Newsreader | (c) 2020 The Newsreader Project Authors, github.com/productiontype/Newsreader | Paper headings |

## Emoji (chat)

| File | What | Licence |
|---|---|---|
| NotoColorEmoji.ttf | Noto Color Emoji v2.047 (Emoji 16.0, colour bitmap font), (c) 2013 Google LLC, github.com/googlefonts/noto-emoji | SIL Open Font License 1.1, full text in `NotoColorEmoji-OFL.txt` |

The emoji picker's list of names and keywords comes from the `emojibase-data` npm package (MIT, (c) Miles Johnson), a dev
dependency of `web/`. `web/scripts/build-emoji.mjs` turns it into `web/src/views/chat/emoji-data.json`, a lazy chunk of the app.
Emoji newer than Emoji 16.0 are left out because the bundled font cannot draw them. The font file is loaded only when a page
shows an emoji (`unicode-range` in `fonts.css`).

The Lucide icons (ISC) and uPlot (MIT) are compiled into the app bundle; their licences are in `web/node_modules/*/LICENSE`.

To add a font for another script, drop a `.woff2` here and reference it with `@font-face` in a theme's `theme.css`.
