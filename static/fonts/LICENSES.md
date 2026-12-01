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

The Lucide icons (ISC) and uPlot (MIT) are compiled into the app bundle; their licences are in `web/node_modules/*/LICENSE`.

To add a font for another script, drop a `.woff2` here and reference it with `@font-face` in a theme's `theme.css`.
