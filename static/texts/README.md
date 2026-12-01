# Texts (every word the site shows)

All wording lives in `en.json`. Edit a value, save, reload the page (Ctrl+F5). No rebuild, no coding.

The teacher, data and validator screens keep their words in a second file, `en.teacher.json`, with exactly the same
rules (and `errors.<code>` texts they need that `en.json` lacks). A second language works the same way:
`es.json` plus `es.teacher.json`.

## How the file works
- One line per text: `"key": "Text shown"`. Change only the part on the right of the colon.
- Keep the quotes and the comma at the end of the line. JSON has no comments, so this file explains it.
- `{name}` style words are **placeholders** that the site fills in. Keep them exactly, but you may move them:
  `"board.entrants": "{n} entrants"` shows "17 entrants". Moving it is fine: `"{n} people competing"`.
- To show a quote mark inside a text write `\"`. To show a backslash write `\\`.
- If a key is missing, the site shows a readable version of the key (for example `board.not_ranked` shows "Not ranked"), so nothing breaks.

## Key groups (the first word is the screen)
| Group | What it covers |
|---|---|
| `app`, `common`, `unit` | Site name, shared words (Cancel, Copy, Undo...), units (ms, MB, min) |
| `nav`, `role`, `notif` | Top tabs, phone bottom bar, menus, role names, notifications |
| `home` | Home page, teacher "Needs you" queue, student status |
| `board.*` | Leaderboard: header, columns, cards, chips (`board.chip.*`), legend (`board.legend.*`), tabs |
| `chart` | Line chart labels (best line, top ranked, commit lines) |
| `evals`, `eval` | My evals list and chart (`evals.*`), eval detail, gallery, latency, logs (`eval.*`) |
| `control` | Teacher control panel: group names `control.group.*`, field labels `control.f.*`, help `control.help.*`, option names `control.opt.*`, button names `control.action.*`, messages |
| `chat` | Chat panel, composer, reaction names (`chat.reaction.*`) |
| `appearance` | Theme gallery and personal options |
| `tv` | TV board texts |
| `state`, `outcome`, `latency`, `mode` | Words for challenge state, eval result, latency verdict, entry mode |
| `soon` | Placeholder pages that are not built yet |
| `data`, `images`, `upload`, `import`, `label`, `pools`, `inbox`, `export` | Data screens (`en.teacher.json`): image list, upload, YOLO import, labeling tool, pools, inbox, export |
| `groups`, `users`, `entrants`, `classes`, `gogs`, `site`, `audit`, `health`, `admin` | Teacher screens (`en.teacher.json`) |
| `validate`, `code`, `flags`, `notes`, `rerun`, `ties` | Validator tools (`en.teacher.json`) |
| `errors.<code>` | Messages for server errors. The server sends a code such as `forbidden`; the site shows `errors.forbidden` |

## Teacher text files
The teacher and validator screens keep their wording in `en.teacher.json` (same format). The site loads
`en.json`, then `en.teacher.json`, then the chosen language and its `.teacher` file; a later file wins if a key
appears twice. The file may be missing, and then only `en.json` is used. For another language add
`es.json` and, if needed, `es.teacher.json`.

## Add a second language
1. Copy `en.json` to a new file named with the two-letter language code, for example `es.json`.
2. Translate the values on the right. Keep keys, quotes and `{placeholders}` unchanged.
   Texts you have not translated yet fall back to English automatically.
3. Switch to it:
   - for one visit: add `?lang=es` to the address, for example `http://hub/?lang=es`;
   - to remember it in this browser: open the browser console and run `localStorage.setItem('chub.lang','es')`
     (run `localStorage.removeItem('chub.lang')` to go back to English).
4. If the new language needs another alphabet, add a font for it: see `static/fonts/README.md`.
