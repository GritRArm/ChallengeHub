"""The full-page chat (views/Chat.svelte) and the main navigation, against the REAL hub with seeded data.

Covers: grouped channels, no side panel, role tabs and the unread badge, Enter / Shift+Enter, the emoji picker (lazy chunk, search,
recent, reactions with any emoji, the bundled colour font), photos (button, paste, drag and drop, limits, viewer), edit and delete by the
author, the teacher tools (pin banner, history, mute, delete, lock), people by role with the muted marker, light theme, and the phone
layout (drawers, bottom bar, no sideways scroll). Screenshots go to tests/ui/screens/chat_*.png.

The web app is built into a temp folder (tests/ui/teacher_build.py): the live static/app is never touched.
Run: .venv/bin/python -m pytest -q -p no:cacheprovider tests/ui/test_chat_page.py     (first run builds the web app, ~10 s)
"""
from __future__ import annotations

import io
import sys
import time
from pathlib import Path

import httpx
import pytest
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import seed_demo  # noqa: E402
import teacher_build  # noqa: E402
from conftest_real import new_page, no_hscroll, ui_login, wait_js  # noqa: E402

PW = seed_demo.PASSWORD
SLUG = "fruit-2026"
SHOTS = Path(__file__).parent / "screens"


def png(color=(200, 60, 60), size=(640, 420)) -> bytes:
    im = Image.new("RGB", size, color)
    ImageDraw.Draw(im).ellipse((120, 90, 420, 300), fill=(232, 197, 71))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


@pytest.fixture(scope="module")
def static_dir(tmp_path_factory):
    return teacher_build.build(tmp_path_factory.mktemp("web"))


@pytest.fixture(scope="module")
def demo(static_dir):
    from hub import app as hub_app
    hub_app.STATIC_DIR = static_dir                     # serve the temp build instead of static/
    with seed_demo.start_demo() as d:
        yield d


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def login(browser, demo, name="minsu", width=1280, height=800, teacher=False):
    ctx, page, errors = new_page(browser, width, height)
    ui_login(page, demo.url, *(seed_demo.TEACHER if teacher else (name, PW)))
    return ctx, page, errors


def open_chat(page, demo, channel: str | None = None):
    page.goto(f"{demo.url}/chat" + (f"?c={channel}" if channel else ""))
    page.wait_for_selector(".chat .composer textarea:not([disabled])")
    page.wait_for_selector(".chat .list:not(:has(.sk))")


def challenge_channel(demo) -> int:
    return next(c["id"] for c in demo.teacher.get("/api/channels").json()["channels"] if c["kind"] == "challenge")


def say(demo, who: str, text: str, channel: int | None = None, **kw) -> dict:
    c = demo.teacher if who == "teacher" else demo.login(who)
    r = c.post(f"/api/channels/{channel or challenge_channel(demo)}/messages", json={"body": text, **kw})
    assert r.status_code in (200, 201), r.text
    return r.json()["message"]


def shot(page, name: str):
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=str(SHOTS / f"chat_{name}.png"))


# ------------------------------------------------------------------------------------------------ layout and navigation
def test_full_page_chat_three_columns_no_side_panel(browser, demo):
    ctx, p, errors = login(browser, demo)
    open_chat(p, demo)
    assert p.locator(".chan").count() >= 3 and p.locator(".people .who").count() >= 3
    secs = p.eval_on_selector_all(".side.l .sec", "els => els.map(e => e.textContent.trim())")
    assert secs[0] == "Whole school" and "Fruit Detect 2026" in secs                      # school, then one block per challenge
    assert p.locator("header.hdr [aria-label='Chat'][aria-pressed]").count() == 0          # the old toggle button is gone
    assert p.locator(".aside, .grip").count() == 0
    tab = p.locator("nav.tabs a.tab[aria-current=page]")
    assert tab.count() == 1 and "Chat" in tab.inner_text()
    p.goto(f"{demo.url}/c/{SLUG}/board")                                                   # any other page: no chat panel either
    p.wait_for_selector(".row .c")
    assert p.locator(".chat").count() == 0 and no_hscroll(p)[0] <= no_hscroll(p)[1]
    shot(p, "desktop_student")
    assert errors == []
    ctx.close()


def test_H22_automatic_messages_render_their_text_on_the_real_server(browser, demo):
    """The server names an automatic message's text `key` ("challenge.paused", "text"): the page must show its words,
    never crash on it (a demo channel with such a message once left the whole chat page on its skeleton)."""
    from hub import channel, db
    cid = challenge_channel(demo)
    title = db.scalar("SELECT title FROM challenges WHERE slug=?", (SLUG,))
    channel.post_system(cid, "challenge.paused", {"title": title})
    channel.post_system(cid, "text", {"text": "Lab closes at 17:00"})
    ctx, p, errors = login(browser, demo)
    open_chat(p, demo, str(cid))
    p.wait_for_selector(f".sys:has-text('{title} is paused.')")
    assert p.locator(".sys", has_text="Lab closes at 17:00").count() == 1
    assert errors == []
    ctx.close()


def test_tabs_per_role(browser, demo):
    ctx, p, errors = login(browser, demo, "minsu")
    p.goto(f"{demo.url}/c/{SLUG}/board")
    p.wait_for_selector(".row .c")
    assert p.eval_on_selector_all("nav.tabs a.tab", "els => els.map(e => e.textContent.trim().replace(/^[0-9+]+/, '').replace(/[0-9+]+$/, ''))") == ["Home", "Board", "Evals", "My model", "Chat"]
    ctx.close()
    ctx, p, errors = login(browser, demo, teacher=True)
    p.goto(f"{demo.url}/c/{SLUG}/board")
    p.wait_for_selector(".row .c")
    assert p.eval_on_selector_all("nav.tabs a.tab", "els => els.map(e => e.textContent.trim().replace(/^[0-9+]+/, '').replace(/[0-9+]+$/, ''))") == ["Home", "Board", "Chat", "Images", "Control"]
    hrefs = p.eval_on_selector_all("nav.tabs a.tab", "els => els.map(e => e.getAttribute('href'))")
    assert hrefs[3] == "/images" and hrefs[2] == "/chat"
    ctx.close()
    # a validator: Home, Board, Chat, Data (-> /validate)
    r = httpx.post(demo.url + "/api/signup", headers={"X-CHUB": "1"}, json={"username": "valerie", "password": PW, "name": "Valerie Ng", "nickname": "Valerie",
                                                                              "role": "validator", "gogs_url": "http://gogs.lan:3000/valerie"})
    assert r.status_code in (200, 201), r.text
    demo.teacher.post(f"/api/users/{r.json()['user']['id']}/approve", json={})
    ctx, p, errors = login(browser, demo, "valerie")
    p.goto(f"{demo.url}/c/{SLUG}/board")
    p.wait_for_selector(".row .c")
    assert p.eval_on_selector_all("nav.tabs a.tab", "els => els.map(e => e.textContent.trim().replace(/^[0-9+]+/, '').replace(/[0-9+]+$/, ''))") == ["Home", "Board", "Chat", "Data"]
    assert p.eval_on_selector("nav.tabs a.tab:nth-child(4)", "e => e.getAttribute('href')") == f"/c/{SLUG}/validate"
    ctx.close()


def test_unread_badge_on_chat_tab_follows_the_poll_and_clears_when_read(browser, demo):
    ctx, p, errors = login(browser, demo, "priya")
    p.goto(f"{demo.url}/c/{SLUG}/board")
    p.wait_for_selector(".row .c")
    for i in range(3):
        say(demo, "omar", f"badge test {i} {time.time()}")
    wait_js(p, "!!document.querySelector('[data-testid=chat-badge]')", 20)
    badge = lambda: int((p.inner_text("[data-testid=chat-badge]") if p.locator("[data-testid=chat-badge]").count() else "0").strip().rstrip("+") or 0)  # noqa: E731
    before = badge()
    assert before >= 3
    p.click("nav.tabs a.tab:has-text('Chat')")
    p.wait_for_selector(".chat .msg")
    wait_js(p, f"!document.querySelector('[data-testid=chat-badge]') || parseInt(document.querySelector('[data-testid=chat-badge]').textContent) <= {before - 3}", 10)
    assert p.locator(".chan.on .badge").count() == 0                                          # the open channel is read
    after = badge()                                                                           # (other channels may still have news)
    # a new message in ANOTHER channel while I am here: the badge grows by one
    general = next(c["id"] for c in demo.teacher.get("/api/channels").json()["channels"] if c["kind"] == "general")
    say(demo, "omar", "elsewhere", channel=general)
    wait_js(p, f"parseInt((document.querySelector('[data-testid=chat-badge]') || {{textContent: '0'}}).textContent) > {after}", 20)
    assert p.locator(".chan:has-text('general') .badge").count() == 1
    # reading the open channel never marks the others read
    assert badge() > after
    assert errors == []
    ctx.close()


# ------------------------------------------------------------------------------------------------ writing
def test_enter_sends_shift_enter_makes_a_new_line_draft_kept_per_channel(browser, demo):
    ctx, p, errors = login(browser, demo, "minsu")
    open_chat(p, demo)
    p.click(".composer textarea")
    p.keyboard.type("first line")
    p.keyboard.press("Shift+Enter")
    p.keyboard.type("second line")
    assert p.input_value(".composer textarea") == "first line\nsecond line"
    assert p.locator(".chat .msg:has-text('second line')").count() == 0                     # nothing sent yet
    p.click(".chan:has-text('general')")                                                    # draft stays with its channel
    p.wait_for_selector(".chan.on:has-text('general')")
    assert p.input_value(".composer textarea") == ""
    p.click(f".chan:has-text('{SLUG}')")
    p.wait_for_selector(".chan.on:has-text('fruit')")
    assert p.input_value(".composer textarea") == "first line\nsecond line"
    p.press(".composer textarea", "Enter")
    p.wait_for_selector(".chat .msg:has-text('second line')")
    assert p.input_value(".composer textarea") == ""
    assert "first line\nsecond line" in demo.teacher.get(f"/api/channels/{challenge_channel(demo)}/messages").json()["messages"][-1]["body"]
    assert errors == []
    ctx.close()


def test_mention_suggestions_keyboard_and_people_click(browser, demo):
    ctx, p, errors = login(browser, demo, "minsu")
    open_chat(p, demo)
    p.click(".composer textarea")
    p.keyboard.type("hi @ai")
    p.wait_for_selector(".sugg [role=option]")
    assert "@Aiko" in p.inner_text(".sugg")
    p.keyboard.press("Tab")
    assert p.input_value(".composer textarea").startswith("hi @Aiko ")
    p.fill(".composer textarea", "")
    p.click(".people .who:has-text('Omar')")                                                # a click on a name adds the mention
    assert p.input_value(".composer textarea").strip() == "@Omar"
    # only the teacher may suggest @everyone
    p.fill(".composer textarea", "@eve")
    assert p.locator(".sugg").count() == 0
    ctx.close()
    ctx, t, errors = login(browser, demo, teacher=True)
    open_chat(t, demo)
    t.click(".composer textarea")
    t.keyboard.type("@eve")
    t.wait_for_selector(".sugg:has-text('@everyone')")
    ctx.close()


# ------------------------------------------------------------------------------------------------ emoji
def test_emoji_picker_lazy_search_recent_and_colour_font(browser, demo):
    ctx, p, errors = login(browser, demo, "kenji")
    seen = []
    p.on("request", lambda r: seen.append(r.url))
    open_chat(p, demo)
    assert not any("emoji-data" in u for u in seen) and not any("NotoColorEmoji" in u for u in seen)   # nothing heavy before it is needed
    p.click("button[aria-label='Emoji']")
    p.wait_for_selector("[role=dialog][aria-label='Emoji picker'] .emo")
    assert any("emoji-data" in u for u in seen)                                              # the list is a lazy chunk
    assert p.locator(".picker .cat").count() == 10                                           # Frequent + 9 groups
    p.fill(".picker input", "banana")
    p.wait_for_selector(".picker .emo[aria-label='banana']")
    p.click(".picker .emo[aria-label='banana']")
    assert "🍌" in p.input_value(".composer textarea")
    p.fill(".picker input", "fire flame")                                                    # every word must match (name or keyword)
    p.wait_for_selector(".picker .emo[aria-label='fire']")
    p.fill(".picker input", "zzzzqq")
    p.wait_for_selector(".picker .note:has-text('No emoji found')")
    p.fill(".picker input", "")
    p.click(".picker .cat:has-text('Food')")
    assert p.locator(".picker .emo").count() > 100
    p.click(".picker .cat:has-text('Flags')")
    assert p.locator(".picker .emo").count() > 200
    p.click(".picker .cat:has-text('Frequent')")
    assert p.locator(".picker .emo").first.get_attribute("aria-label") == "banana"          # most recent first
    saved = p.evaluate("JSON.parse(localStorage.getItem('chub.emoji.recent'))")
    assert saved[0] == "🍌"
    p.keyboard.press("Escape")
    p.wait_for_selector(".picker", state="detached")
    p.press(".composer textarea", "Enter")
    p.wait_for_selector(".chat .msg:has-text('🍌')")
    wait_js(p, "[...document.fonts].some(f => f.family.includes('Noto Color Emoji') && f.status === 'loaded')", 20)   # the bundled font, offline
    assert any("NotoColorEmoji.ttf" in u for u in seen)
    shot(p, "emoji_sent")
    assert errors == []
    ctx.close()


def test_reactions_with_any_emoji_plus_button_toggle_and_poll(browser, demo):
    m = say(demo, "aiko", f"react to me {time.time()}")
    ctx, p, errors = login(browser, demo, "hana")
    ctx2, q, err2 = login(browser, demo, "aiko")
    open_chat(p, demo)
    open_chat(q, demo)
    msg = p.locator(f".chat .msg[data-mid='{m['id']}']")
    msg.hover()
    msg.locator("button[aria-label='React']").click()
    p.fill(".picker input", "rocket")
    p.click(".picker .emo[aria-label='rocket']")
    p.wait_for_selector(f".msg[data-mid='{m['id']}'] .rpill.me")
    assert "🚀" in msg.locator(".rpill.me").inner_text() and msg.locator(".rpill.me .num").inner_text() == "1"
    q.wait_for_selector(f".msg[data-mid='{m['id']}'] .rpill:has-text('🚀')", timeout=15000)   # the other browser sees it through the poll
    q.click(f".msg[data-mid='{m['id']}'] .rpill:has-text('🚀')")                                # joins the same reaction
    p.wait_for_selector(f".msg[data-mid='{m['id']}'] .rpill:has-text('2')", timeout=15000)
    # the + button next to existing reactions opens the picker again
    msg.locator(".rpill.add").click()
    p.fill(".picker input", "flag japan")
    p.click(".picker .emo[aria-label='flag: Japan']")
    p.wait_for_selector(f".msg[data-mid='{m['id']}'] .rpill:has-text('🇯🇵')")
    got = demo.login("hana").get(f"/api/channels/{challenge_channel(demo)}/messages").json()["messages"]
    mine = next(x for x in got if x["id"] == m["id"])["reactions"]
    assert set(mine) == {"🚀", "🇯🇵"} and mine["🚀"]["n"] == 2
    # clicking my own pill takes it back
    p.click(f".msg[data-mid='{m['id']}'] .rpill.me:has-text('🚀')")
    p.wait_for_selector(f".msg[data-mid='{m['id']}'] .rpill:has-text('🚀'):not(.me)")
    assert errors == [] and err2 == []
    ctx.close(); ctx2.close()


# ------------------------------------------------------------------------------------------------ photos
def test_photos_button_paste_drop_limit_send_and_viewer(browser, demo):
    ctx, p, errors = login(browser, demo, "sofia")
    open_chat(p, demo)
    inp = "[data-testid=photo-input]"
    p.set_input_files(inp, [{"name": "IMG_2041.png", "mimeType": "image/png", "buffer": png()}])
    p.wait_for_selector(".tray .th:not(.up)")
    assert p.locator(".tray .th").count() == 1
    # paste an image from the clipboard
    p.click(".composer textarea")
    p.evaluate("""async (b64) => {
        const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
        const dt = new DataTransfer(); dt.items.add(new File([bin], 'pasted.png', {type: 'image/png'}));
        document.querySelector('.composer textarea').dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
    }""", __import__("base64").b64encode(png((40, 120, 200))).decode())
    wait_js(p, "document.querySelectorAll('.tray .th').length === 2 && !document.querySelector('.tray .th.up')", 20)
    # drag and drop onto the message area shows the drop hint, then adds the photo
    p.evaluate("""async (b64) => {
        const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
        const dt = new DataTransfer(); dt.items.add(new File([bin], 'dropped.png', {type: 'image/png'}));
        const el = document.querySelector('.chat .main');
        el.dispatchEvent(new DragEvent('dragenter', {dataTransfer: dt, bubbles: true, cancelable: true}));
        el.dispatchEvent(new DragEvent('dragover', {dataTransfer: dt, bubbles: true, cancelable: true}));
        await new Promise(r => setTimeout(r, 80));
        window.__dropSeen = !!document.querySelector('.chat .drop');
        el.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
    }""", __import__("base64").b64encode(png((60, 160, 90))).decode())
    assert p.evaluate("window.__dropSeen") is True
    wait_js(p, "document.querySelectorAll('.tray .th').length === 3 && !document.querySelector('.tray .th.up')", 20)
    # at most 4 per message, a non-picture and a too big file are refused with a reason
    p.set_input_files(inp, [{"name": f"x{i}.png", "mimeType": "image/png", "buffer": png((i * 30, 20, 20))} for i in range(3)])
    p.wait_for_selector(".composer .senderr:has-text('At most 4 photos')")
    wait_js(p, "document.querySelectorAll('.tray .th').length === 4 && !document.querySelector('.tray .th.up')", 20)
    p.click(".tray .th >> nth=3 >> .rm")                                                         # remove one: three left
    assert p.locator(".tray .th").count() == 3
    p.set_input_files(inp, [{"name": "notes.txt", "mimeType": "text/plain", "buffer": b"hello"}])
    p.wait_for_selector(".composer .senderr:has-text('notes.txt is not a picture')")
    p.set_input_files(inp, [{"name": "huge.png", "mimeType": "image/png", "buffer": b"\x89PNG\r\n\x1a\n" + b"0" * (10 * 1024 * 1024 + 10)}])
    p.wait_for_selector(".composer .senderr:has-text('larger than 10 MB')")
    # send photos with text; the message shows the pictures
    p.fill(".composer textarea", "Banana is hard on the checkered cloth")
    p.press(".composer textarea", "Enter")
    p.wait_for_selector(".chat .msg:has-text('checkered cloth') [data-testid=msg-photos] img")
    assert p.locator(".tray").count() == 0 and p.input_value(".composer textarea") == ""
    wait_js(p, "[...document.querySelectorAll('[data-testid=msg-photos] img')].every(i => i.complete && i.naturalWidth > 0)", 15)
    assert p.locator("[data-testid=msg-photos] img").count() >= 3
    shot(p, "photos")
    # the viewer: open, arrows, Escape
    p.click("[data-testid=msg-photos] .pb >> nth=0")
    p.wait_for_selector(".vw img")
    wait_js(p, "document.querySelector('.vw img').naturalWidth > 0", 10)
    assert p.locator(".vw").count() == 1 and "1 / 3" in p.inner_text(".vw .bar")
    p.keyboard.press("ArrowRight")
    assert "2 / 3" in p.inner_text(".vw .bar")
    p.keyboard.press("Escape")
    p.wait_for_selector(".vw", state="detached")
    # a photo-only message works, and a student outside the channel cannot read the file
    p.set_input_files(inp, [{"name": "only.png", "mimeType": "image/png", "buffer": png((9, 99, 199))}])
    p.wait_for_selector(".tray .th:not(.up)")
    p.click("button[aria-label='Send']")
    p.wait_for_selector(".chat .msg:last-of-type [data-testid=msg-photos]")
    last = demo.login("sofia").get(f"/api/channels/{challenge_channel(demo)}/messages").json()["messages"][-1]
    assert last["body"] == "" and len(last["attachments"]) == 1
    assert errors == [] or all("Failed to load" in e for e in errors)
    ctx.close()


def test_bad_photo_shows_error_and_nothing_is_sent(browser, demo):
    ctx, p, errors = login(browser, demo, "elena")
    open_chat(p, demo)
    p.set_input_files("[data-testid=photo-input]", [{"name": "fake.png", "mimeType": "image/png", "buffer": b"\x89PNG\r\n\x1a\n" + b"not really a picture" * 20}])
    p.wait_for_selector(".composer .senderr")
    assert "fake.png" in p.inner_text(".composer .senderr")
    p.wait_for_selector(".tray .th", state="detached", timeout=8000)
    ctx.close()


# ------------------------------------------------------------------------------------------------ edit, delete, teacher tools
def test_author_edit_delete_and_everyone_sees_the_edited_mark(browser, demo):
    ctx, p, errors = login(browser, demo, "lucas")
    ctx2, q, err2 = login(browser, demo, "priya")
    open_chat(p, demo)
    open_chat(q, demo)
    text = f"typo here {time.time():.0f}"
    p.fill(".composer textarea", text)
    p.press(".composer textarea", "Enter")
    msg = p.locator(f".chat .msg:has-text('{text}')")
    msg.wait_for()
    msg.hover()
    msg.locator("[data-testid=msg-edit]").click()
    p.fill(".msg textarea", text.replace("typo", "fixed"))
    p.press(".msg textarea", "Enter")
    p.wait_for_selector(".chat .msg:has-text('fixed here') .edmark")
    q.wait_for_selector(".chat .msg:has-text('fixed here') .edmark", timeout=15000)
    # students do not see Edit / Delete on other people's messages
    other = q.locator(".chat .msg:has-text('fixed here')")
    other.hover()
    assert other.locator("[data-testid=msg-edit], [data-testid=msg-delete], [data-testid=msg-pin]").count() == 0
    # the author deletes with a confirmation
    msg = p.locator(".chat .msg:has-text('fixed here')")
    msg.hover()
    msg.locator("[data-testid=msg-delete]").click()
    p.wait_for_selector("[role=dialog]:has-text('Delete this message?')")
    p.click("[data-testid=delete-confirm]")
    p.wait_for_selector(".chat .msg:has-text('fixed here')", state="detached")
    q.wait_for_selector(".chat .sys:has-text('Message removed')", timeout=15000)
    assert errors == [] and err2 == []
    ctx.close(); ctx2.close()


def test_teacher_pin_banner_history_mute_delete_and_lock(browser, demo):
    chan = challenge_channel(demo)
    victim = say(demo, "yuna", f"please pin me {time.time():.0f}")
    ctx, t, errors = login(browser, demo, teacher=True)
    ctx2, s, err2 = login(browser, demo, "yuna")
    open_chat(t, demo)
    open_chat(s, demo)
    msg = t.locator(f".chat .msg[data-mid='{victim['id']}']")
    msg.hover()
    msg.locator("[data-testid=msg-pin]").click()
    t.wait_for_selector("[data-testid=pinned-banner]:has-text('please pin me')")
    s.wait_for_selector("[data-testid=pinned-banner]:has-text('please pin me')", timeout=15000)   # students see the banner too
    assert s.locator(f".msg[data-mid='{victim['id']}'].pinned").count() == 1
    shot(t, "teacher_pinned")
    # a click on the banner keeps us in the chat; the pinned view lists it
    t.click("[data-testid=chat-pins]")
    t.wait_for_selector(".pinlist .pin:has-text('please pin me')")
    t.click("[data-testid=chat-pins]")
    # edit history: the author edits, the teacher reads the old text
    c = demo.login("yuna")
    c.patch(f"/api/messages/{victim['id']}", json={"body": "pin me please (edited)"})
    t.wait_for_selector(f".msg[data-mid='{victim['id']}'] button.edmark", timeout=15000)
    t.locator(f".msg[data-mid='{victim['id']}'] button.edmark").click()
    t.wait_for_selector("[data-testid=history-list]:has-text('please pin me')")
    t.keyboard.press("Escape")
    # mute from the toolbar; the people list shows "muted" to the teacher only
    msg = t.locator(f".chat .msg[data-mid='{victim['id']}']")
    msg.hover()
    msg.locator("[data-testid=msg-mute]").click()
    t.wait_for_selector("[role=dialog]:has-text('Mute Yuna')")
    t.select_option("#mu-d", "1h")
    t.click("button:has-text('Mute') >> nth=-1")
    t.wait_for_selector(".people .who:has-text('Yuna') .muted-tag")
    s.reload()
    s.wait_for_selector(".chat .composer textarea[disabled]", timeout=15000)
    assert s.locator(".people .muted-tag").count() == 0                                          # not shown to students
    t.click("[data-testid=chat-mod]")
    t.click("button:has-text('Muted people')")
    t.wait_for_selector("[data-testid=mute-list]:has-text('Yuna')")
    t.click("[data-testid=mute-list] button:has-text('Lift')")
    t.wait_for_selector("[data-testid=mute-list]", state="detached")                           # nobody is muted any more: "Nobody is muted here."
    t.keyboard.press("Escape")
    t.wait_for_selector("[role=dialog]", state="detached")
    # delete someone else's message: "removed", the text stays in the audit
    msg = t.locator(f".chat .msg[data-mid='{victim['id']}']")
    msg.hover()
    msg.locator("[data-testid=msg-delete]").click()
    t.click("[data-testid=delete-confirm]")
    t.wait_for_selector(f".msg[data-mid='{victim['id']}']", state="detached")
    t.wait_for_selector("[data-testid=pinned-banner]", state="detached")                         # a removed message is unpinned
    import sqlite3
    row = sqlite3.connect(str(demo.cfg.data_dir / "hub.sqlite")).execute("SELECT before FROM audit WHERE action='message.remove' ORDER BY id DESC LIMIT 1").fetchone()
    assert row and "pin me please" in row[0]
    # lock: students' composer turns off
    t.click("[data-testid=chat-mod]")
    t.click("button:has-text('Lock channel')")
    t.wait_for_selector("[data-testid=chat-locked]")
    ctx2.close()
    ctx3, s2, e3 = login(browser, demo, "mateo")
    s2.goto(f"{demo.url}/chat")
    s2.wait_for_selector(".chat .composer textarea[disabled]")
    t.click("[data-testid=chat-mod]")
    t.click("button:has-text('Unlock channel')")
    t.wait_for_selector("[data-testid=chat-locked]", state="detached")
    assert errors == [] and e3 == []
    ctx.close(); ctx3.close()
    _ = chan


def test_deleted_message_hides_its_photos_for_everybody(browser, demo):
    c = demo.login("tariq2")
    chan = challenge_channel(demo)
    r = c.post(f"/api/channels/{chan}/attachments", content=png())
    assert r.status_code == 201, r.text
    pid = r.json()["attachment"]["id"]
    m = c.post(f"/api/channels/{chan}/messages", json={"body": "photo to be removed", "attachments": [pid]}).json()["message"]
    assert demo.login("hana").get(f"/api/attachments/{pid}/full").status_code == 200
    assert demo.teacher.delete(f"/api/messages/{m['id']}").status_code == 200
    assert demo.login("hana").get(f"/api/attachments/{pid}/full").status_code == 404
    assert demo.login("hana").get(f"/api/attachments/{pid}/thumb").status_code == 404


# ------------------------------------------------------------------------------------------------ themes and phone
def test_light_theme_and_all_nine_themes_render_the_page(browser, demo):
    ctx, p, errors = login(browser, demo, "minsu")
    open_chat(p, demo)
    say(demo, "aiko", "theme check with an emoji 🎉 and @Minsu")
    themes = p.evaluate("fetch('/static/themes/index.json').then(r => r.json())")
    ids = [t["id"] if isinstance(t, dict) else t for t in (themes if isinstance(themes, list) else themes.get("themes", []))]
    assert len(ids) == 9, ids
    for tid in ids:
        p.evaluate("(id) => document.documentElement.setAttribute('data-theme', id)", tid)
        p.wait_for_timeout(250)
        # text must be readable on the message column: foreground and background differ enough
        ratio = p.evaluate("""() => {
            const lum = (c) => { const m = c.match(/[\\d.]+/g).map(Number); const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
              return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
            const t = document.querySelector('.msg .txt'); const bg = getComputedStyle(document.querySelector('.chat .main')).backgroundColor;
            const a = lum(getComputedStyle(t).color), b = lum(bg); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); }""")
        assert ratio >= 4.5, (tid, ratio)
        if tid in ("paper", "midnight", "projector"):
            shot(p, f"theme_{tid}")
    assert errors == []
    ctx.close()


def test_phone_layout_drawers_bottom_bar_send_no_sideways_scroll(browser, demo):
    ctx, p, errors = login(browser, demo, "minsu", width=390, height=844)
    p.goto(f"{demo.url}/c/{SLUG}/board")
    p.wait_for_selector("nav.bar")
    labels = p.eval_on_selector_all("nav.bar > a, nav.bar > button", "els => els.map(e => e.textContent.trim().replace(/^[0-9+]+/, '').replace(/[0-9+]+$/, ''))")
    assert labels == ["Home", "Board", "Evals", "My model", "Chat", "More"], labels
    p.click("nav.bar a:has-text('Chat')")
    p.wait_for_selector(".chat .composer textarea:not([disabled])")
    p.wait_for_selector(".chat .msg")
    assert no_hscroll(p)[0] <= no_hscroll(p)[1]
    assert p.locator(".side.l.open").count() == 0
    assert not p.is_visible(".side.l .chan >> nth=0")                                         # the channel list is a closed drawer
    p.click("button[aria-label='Channels']")
    p.wait_for_selector(".side.l.open .chan")
    shot(p, "phone_drawer")
    p.click(".side.l .chan:has-text('general')")
    p.wait_for_selector(".chan.on:has-text('general')", state="attached")
    assert p.locator(".side.l.open").count() == 0
    p.fill(".composer textarea", "hello from a phone")
    p.click("button[aria-label='Send']")
    p.wait_for_selector(".chat .msg:has-text('hello from a phone')")
    p.click("button[aria-label='Show people']")
    p.wait_for_selector(".side.r.open .who")
    p.keyboard.press("Escape")
    p.wait_for_selector(".side.r.open", state="detached")
    # the emoji picker is a bottom sheet
    p.click("button[aria-label='Emoji']")
    p.wait_for_selector(".picker.sheet .emo")
    box = p.eval_on_selector(".picker.sheet", "e => { const r = e.getBoundingClientRect(); return [r.left, r.right, r.bottom, innerWidth, innerHeight]; }")
    assert box[0] >= 0 and box[1] <= box[3] and abs(box[2] - box[4]) < 2
    shot(p, "phone_emoji")
    p.keyboard.press("Escape")
    assert no_hscroll(p)[0] <= no_hscroll(p)[1]
    assert errors == []
    ctx.close()
    ctx, p, errors = login(browser, demo, "minsu", width=820, height=900)                      # tablet: people list is a drawer, channels stay
    open_chat(p, demo)
    assert p.is_visible(".side.l") and not p.is_visible(".side.r")
    p.click("button[aria-label='Show people']")
    p.wait_for_selector(".side.r.open .who")
    assert no_hscroll(p)[0] <= no_hscroll(p)[1]
    ctx.close()


# ------------------------------------------------------------------------------------------------ search (H-34 … H-38)
def _bury(demo, token: str, n: int = 55) -> dict:
    """A message with `token`, then n newer filler messages so it is NOT among the 50 loaded ones."""
    m = say(demo, "teacher", f"the {token} was here")
    for i in range(n):
        say(demo, "teacher", f"filler {i} {token[:3]}")
        demo.fake_clock.advance(2)
    return m


def test_search_desktop_shortcut_highlight_keyboard_jump_flash_filters(browser, demo):
    token = f"zebra{int(time.time()) % 100000}"
    target = _bury(demo, token)
    general = next(c["id"] for c in demo.teacher.get("/api/channels").json()["channels"] if c["kind"] == "general")
    other = say(demo, "teacher", f"{token} also in general", channel=general)
    ctx, p, errors = login(browser, demo, "minsu")
    open_chat(p, demo)
    assert p.locator(f".msg[data-mid='{target['id']}']").count() == 0                    # not loaded: only a jump can show it
    p.keyboard.press("Control+k")                                                         # the shortcut opens the panel in place of People
    p.wait_for_selector(".side.r [role=search] input")
    assert p.locator(".people").count() == 0 and p.evaluate("document.activeElement.getAttribute('aria-label')") == "Search text"
    p.keyboard.type(token.upper())                                                        # case-insensitive
    p.wait_for_selector("[data-testid=search-hit] mark")
    marks = p.eval_on_selector_all("[data-testid=search-hit] mark", "els => els.map(e => e.textContent.toLowerCase())")
    assert marks == [token]                                                               # exactly the match, as a text node in <mark>
    assert p.locator("[data-testid=search-hit]").count() == 1 and p.locator(".snip script, .snip img").count() == 0
    assert "also in general" not in p.inner_text(".side.r")                                # scope: this channel only
    shot(p, "search_desktop")
    p.keyboard.press("Enter")                                                             # Enter opens the selected hit
    p.wait_for_selector(f".chat .msg.flash[data-mid='{target['id']}']")
    assert p.locator(".chat .latest").count() == 1                                        # a jumped-to page (H-27)
    assert p.locator(".side.r [role=search]").count() == 1                                # the panel stays open on a desktop
    # all channels: both hits, the channel name shows, a click switches channel and flashes the message
    p.click("button:has-text('All channels')")
    p.wait_for_selector("[data-testid=search-hit] >> nth=1")
    assert "in general" in p.inner_text(".side.r")
    p.press(".side.r input", "ArrowDown")                                                 # arrows move the selection ...
    p.press(".side.r input", "ArrowUp")
    p.press(".side.r input", "Enter")                                                     # ... Enter opens the first (newest: general)
    p.wait_for_selector(".chan.on:has-text('general')")
    p.wait_for_selector(f".chat .msg.flash[data-mid='{other['id']}']")
    # filters: a person with no match, Has photo, empty state, hint
    p.select_option(".side.r select", label="From: Minsu")
    p.wait_for_selector(".side.r .empty")
    assert "No messages found" in p.inner_text(".side.r .empty")
    p.select_option(".side.r select", index=0)
    p.fill(".side.r input", "")
    p.wait_for_selector(".side.r .hint")
    p.click("button:has-text('Has photo')")
    p.wait_for_selector(".side.r .empty, [data-testid=search-hit]")
    p.fill(".side.r input", "a")                                                          # one letter is not enough with a filter on? it is sent as text
    p.wait_for_selector(".side.r .senderr:has-text('2 to 100'), .side.r .empty, [data-testid=search-hit]")
    p.click("button:has-text('Has photo')")
    p.fill(".side.r input", "")
    p.wait_for_selector(".side.r .hint")
    # Esc closes and brings People back; Ctrl+F opens again
    p.press(".side.r input", "Escape")
    p.wait_for_selector(".people .who")
    p.keyboard.press("Control+f")
    p.wait_for_selector(".side.r [role=search] input")
    assert no_hscroll(p)[0] <= no_hscroll(p)[1]
    assert errors == []
    ctx.close()


def test_search_load_more_pages_and_photo_filter(browser, demo):
    token = f"melon{int(time.time()) % 100000}"
    for i in range(30):
        say(demo, "teacher", f"{token} number {i}")
    pid = demo.login("sofia").post(f"/api/channels/{challenge_channel(demo)}/attachments", content=png()).json()["attachment"]["id"]
    ph = say(demo, "sofia", f"{token} picture", attachments=[pid])
    ctx, p, errors = login(browser, demo, "minsu")
    open_chat(p, demo)
    p.click("[data-testid=chat-search]")
    p.fill(".side.r input", token)
    p.wait_for_selector("[data-testid=search-hit] >> nth=24")
    assert p.locator("[data-testid=search-hit]").count() == 25 and "25+" in p.inner_text(".side.r .count")
    p.click("button:has-text('Load more')")
    p.wait_for_selector("[data-testid=search-hit] >> nth=30")
    assert p.locator("[data-testid=search-hit]").count() == 31 and p.locator("button:has-text('Load more')").count() == 0
    p.click(".side.r button:has-text('Has photo')")
    p.wait_for_selector("[data-testid=search-hit]:has-text('Sofia')")
    wait_js(p, "document.querySelectorAll('[data-testid=search-hit]').length === 1", 10)
    assert ph["id"]
    assert errors == []
    ctx.close()


def test_search_phone_sheet_jump_no_sideways_scroll(browser, demo):
    token = f"quince{int(time.time()) % 100000}"
    target = _bury(demo, token, 52)
    ctx, p, errors = login(browser, demo, "minsu", width=390, height=844)
    p.goto(f"{demo.url}/chat")
    p.wait_for_selector(".chat .composer textarea:not([disabled])")
    p.wait_for_selector(".chat .msg")
    p.click("[data-testid=chat-search]")
    p.wait_for_selector(".side.r.open.searching [role=search]")
    p.wait_for_timeout(600)                                                                  # the sheet slides in
    box = p.eval_on_selector(".side.r.searching", "e => { const r = e.getBoundingClientRect(); return [r.left, r.right, innerWidth]; }")
    assert box[0] <= 1 and abs(box[1] - box[2]) <= 1                                         # a full-screen sheet
    p.fill(".side.r input", token)
    p.wait_for_selector("[data-testid=search-hit] mark")
    assert no_hscroll(p)[0] <= no_hscroll(p)[1]
    shot(p, "search_phone")
    p.click("[data-testid=search-hit]")
    p.wait_for_selector(f".chat .msg.flash[data-mid='{target['id']}']")
    p.wait_for_selector(".side.r.open", state="detached")                                    # the sheet closes after the jump
    assert no_hscroll(p)[0] <= no_hscroll(p)[1]
    assert errors == []
    ctx.close()
