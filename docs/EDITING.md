# How to edit texts, fonts and colours (no coding, no rebuild)

You only need a text editor (Notepad++, VS Code, nano). After saving, reload the page with **Ctrl+F5**.
Everything here works offline.

On the server the files are in the install folder (`/opt/challenge-hub/` on Linux,
`C:\ChallengeHub\` on Windows — inside the WSL Linux at `/opt/challenge-hub/`).

## 1. Change a text

1. Open `static/texts/en.json`. Each line is `"key": "text"`.
2. Find the text you want: search (Ctrl+F) for the words you see on the screen.
3. Change only the part on the right side. Keep the quotes and the comma.
4. Save and reload with Ctrl+F5.

Example — the board says "Not ranked yet":
```
"board.not_ranked": "Not ranked yet (needs {n} evals)",
```
Change it to:
```
"board.not_ranked": "Waiting for {n} evals",
```
`{n}` is filled in by the site — keep it (you may move it).

Teacher and validator screens keep their texts in `static/texts/en.teacher.json` (same rules).
Error messages are the `errors.…` lines. Full details: `static/texts/README.md`.

**Add a language:** copy `en.json` to `xx.json` (two-letter code), translate the right sides, then open the site with
`?lang=xx`. Missing lines fall back to English.

**If you break the file** (a missing quote or comma), the site still works: it shows the texts it was built with
and a yellow banner at the top names the broken file. Fix the file and reload. Tip: paste the file into any JSON
checker on the dev machine, or run `python -m json.tool static/texts/en.json`.

**One text is not in these files:** the "This browser is not supported" page is written in `static/boot.js`,
because a too-old browser never loads the texts. Edit it there (it is plain English inside quotes).

## 2. Change a font

Fonts live in `static/fonts/` (`.woff2` files) and are listed in `static/fonts/fonts.css`.
Each theme picks its fonts at the top of `static/themes/<theme>/theme.css`:

```css
--font-ui:      "Inter", system-ui, sans-serif;   /* body text and buttons */
--font-heading: "Inter", system-ui, sans-serif;   /* titles */
--font-mono:    ui-monospace, monospace;          /* logs, commit ids */
--font-numbers: "Inter", system-ui, sans-serif;   /* scores, counters */
```

- To use another installed font: change the name in quotes (names are in `fonts.css`).
- To add a new font: copy the `.woff2` file into `static/fonts/`, add one `@font-face` line to `fonts.css`
  (copy an existing line, change the name and file), then use the name in a theme. Steps: `static/fonts/README.md`.
- For another alphabet (e.g. Korean, Cyrillic), add a font that has those letters, and in
  **Admin › Site settings › Nickname alphabets** allow it.

## 3. Change text size

In the same theme file:
```css
--text-s: 14px;   /* when a person picks "Small" */
--text-m: 15px;   /* normal */
--text-l: 17px;   /* "Large" */
```

## 4. Change colours of a theme

`static/themes/<theme>/theme.css` lists every colour with a comment. Change a value like `#0A1020`.
**Do not change the meaning of status colours** (green = success, gold = top, red = the student's own fault,
grey = not counted, amber = waiting) — only their shade.
After editing, check readability (dev kit): `python3 tests/ui/theme_check.py`.

## 5. Make a new theme

1. Copy a theme folder, e.g. `static/themes/ocean` → `static/themes/lagoon`.
2. In the new `theme.css` replace every `ocean` with `lagoon` on the first lines (the `data-theme` name).
3. In `theme.json` change `"name"` and `"description"`.
4. Change colours and fonts. Run the theme check. Reload — it appears in **Appearance**.
5. To hide a theme from everyone: **Admin › Site settings › Hidden themes**. To set the default: **Default theme**.

## 6. What needs the dev kit (a rebuild)

Changing **layout or behaviour** of a screen means editing `web/src/…` and rebuilding:
`tools/dev.sh build` (works offline with the dev kit from the USB stick). Texts, fonts, sizes and colours never need it.
