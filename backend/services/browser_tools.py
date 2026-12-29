"""Chotuu's own Chrome window, driven by the Butler agent.

Chrome runs with a separate profile on F: (data/chrome_profile), so your normal Chrome is untouched. You log in to
sites (LinkedIn, Indeed, ...) in that window once; the logins stay. Playwright attaches over the DevTools port
(localhost only). Pages are described to the brain as numbered elements: "[12] button "Easy Apply"". The brain
acts on those numbers.

Hard rules here, independent of the brain:
- never types into password fields (you log in yourself)
- reports CAPTCHAs instead of touching them (you solve them)
- clicking anything that submits/sends/pays/deletes needs your approval (see RISKY_CLICK in butler_agent)."""

import json
import logging
import re as _re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent.parent
PROFILE_DIR = ROOT / "data" / "chrome_profile"
CDP_PORT = 9222
CHROME_PATHS = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")]
MAX_ELEMENTS = 150
MAX_TEXT = 3500

# Runs inside the page: numbers every visible interactive element and returns a compact description
SNAPSHOT_JS = r"""
() => {
  const vis = el => {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0';
  };
  const clean = t => (t || '').replace(/\s+/g, ' ').trim();
  const dialogs = [...document.querySelectorAll('[role=dialog],[aria-modal=true],dialog[open]')].filter(vis);
  const scope = dialogs.length ? dialogs[dialogs.length - 1] : document.body;
  document.querySelectorAll('[data-chotuu-ref]').forEach(e => e.removeAttribute('data-chotuu-ref'));
  const sel = 'a[href],button,input,select,textarea,[role=button],[role=link],[role=checkbox],[role=radio],' +
              '[role=combobox],[role=option],[role=tab],[role=menuitem],[contenteditable=true],label[for]';
  const out = [];
  let n = 0;
  for (const el of scope.querySelectorAll(sel)) {
    if (out.length >= %MAX% || !vis(el)) continue;
    if (el.tagName === 'INPUT' && el.type === 'hidden') continue;
    const id = ++n;
    el.setAttribute('data-chotuu-ref', String(id));
    const tag = el.tagName.toLowerCase();
    const role = el.getAttribute('role') || (tag === 'a' ? 'link' : tag === 'input' ? (el.type || 'text') : tag);
    let label = clean(el.getAttribute('aria-label')) || clean(el.innerText).slice(0, 80);
    if (!label && el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) label = clean(l.innerText); }
    if (!label) { const l = el.closest('label'); if (l) label = clean(l.innerText).slice(0, 80); }
    label = label || clean(el.placeholder) || clean(el.name) || clean(el.title);
    let extra = '';
    if (tag === 'input' || tag === 'textarea') {
      if (['checkbox', 'radio'].includes(el.type)) extra = el.checked ? ' [checked]' : ' [unchecked]';
      else if (el.type === 'file') extra = ' [file upload]';
      else if (el.type === 'password') extra = ' [PASSWORD - never type here]';
      else if (el.value) extra = ` = "${clean(el.value).slice(0, 60)}"`;
      if (el.required) extra += ' [required]';
    }
    if (tag === 'select') {
      const opts = [...el.options].map(o => clean(o.text)).filter(Boolean);
      extra = ` = "${clean(el.options[el.selectedIndex]?.text || '')}" options: ${opts.slice(0, 12).join(' | ')}`;
    }
    if (el.getAttribute('aria-checked')) extra += ` [${el.getAttribute('aria-checked') === 'true' ? 'checked' : 'unchecked'}]`;
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') extra += ' [disabled]';
    out.push(`[${id}] ${role} "${label.replace(/"/g, "'")}"${extra}`);
  }
  // A REAL captcha CHALLENGE the user must solve right now — NOT the passive reCAPTCHA v3 badge, and not an
  // invisible/checkbox widget that only triggers at Submit (we're usually just filling the form; the form is
  // still there below the badge). Only flag the active image-select popup, or a visible hcaptcha/turnstile/arkose.
  const captcha = [...document.querySelectorAll('iframe')].some(f => {
    if (!vis(f)) return false;
    if (f.closest && f.closest('.grecaptcha-badge')) return false;        // reCAPTCHA v3 badge → passive, ignore
    const s = ((f.src || '') + ' ' + (f.title || '')).toLowerCase();
    if (/\/bframe|challenge/.test(s)) return true;                        // reCAPTCHA image-select popup (active)
    return /hcaptcha|turnstile|arkose|funcaptcha/.test(s);               // other visible challenge widgets
  });
  return {
    title: document.title, url: location.href, dialog: dialogs.length > 0, captcha,
    text: clean(scope.innerText).slice(0, %TEXT%), elements: out,
  };
}
""".replace("%MAX%", str(MAX_ELEMENTS)).replace("%TEXT%", str(MAX_TEXT))

# Read an element's current text back after typing, so the brain KNOWS its text actually landed.
READBACK_JS = ("(() => { const e = %s; if (!e) return null;"
               " const v = (e.value != null && e.value !== '') ? e.value : (e.innerText || e.textContent || '');"
               " return (v || '').replace(/\\s+/g, ' ').trim().slice(0, 200); })()")

# Find interactive elements by text/label and number them — lets the brain jump to a control on a busy page
# instead of reading every element and getting lost. Scrolls the first match into view.
FIND_JS = r"""
(q) => {
  const vis = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0'; };
  const clean = t => (t || '').replace(/\s+/g, ' ').trim();
  q = (q || '').toLowerCase().trim();
  document.querySelectorAll('[data-chotuu-ref]').forEach(e => e.removeAttribute('data-chotuu-ref'));
  const sel = 'a[href],button,input,select,textarea,[role=button],[role=link],[role=checkbox],[role=radio],' +
              '[role=combobox],[role=option],[role=tab],[role=menuitem],[contenteditable=true],label[for]';
  const out = []; let n = 0;
  for (const el of document.querySelectorAll(sel)) {
    if (!vis(el)) continue;
    const tag = el.tagName.toLowerCase();
    let label = clean(el.getAttribute('aria-label')) || clean(el.innerText).slice(0, 80) ||
                clean(el.placeholder) || clean(el.getAttribute('title')) || clean(el.name);
    const hay = (label + ' ' + (el.getAttribute('aria-label') || '') + ' ' + (el.placeholder || '') + ' ' +
                 (el.getAttribute('title') || '') + ' ' + (el.name || '')).toLowerCase();
    if (q && !hay.includes(q)) continue;
    const id = ++n; el.setAttribute('data-chotuu-ref', String(id));
    if (n === 1) el.scrollIntoView({block: 'center'});
    const role = el.getAttribute('role') || (tag === 'a' ? 'link' : tag === 'input' ? (el.type || 'text') : tag);
    let extra = '';
    if (tag === 'input' || tag === 'textarea') { if (el.type === 'file') extra = ' [file upload]'; else if (el.required) extra = ' [required]'; }
    out.push(`[${id}] ${role} "${label.replace(/"/g, "'")}"${extra}`);
    if (n >= 12) break;
  }
  return out;
}
"""


def _find_note(q, matches) -> str:
    matches = matches or []
    if not matches:
        return (f'No visible element matches "{q}". It may be off-screen (browser_scroll down/up), or named '
                f'differently (try one short distinctive word), or use browser_read to list everything.')
    return (f'Found {len(matches)} element(s) matching "{q}" (scrolled the first into view). These numbers are current '
            f'— act on the right one by its number (e.g. browser_click or browser_type):\n' + "\n".join(matches))


# A cheap page "signature" taken before and after a click, to notice when a click did nothing (inert element / loop).
SIG_JS = ("({u: location.href, t: document.title,"
          " d: document.querySelectorAll('[role=dialog],[aria-modal=true],dialog[open]').length,"
          " n: document.querySelectorAll('a,button,input,textarea,select').length})")


def _click_note(before, after) -> str:
    try:
        if (before and after and before.get("u") == after.get("u") and before.get("t") == after.get("t")
                and before.get("d") == after.get("d") and abs((before.get("n") or 0) - (after.get("n") or 0)) <= 1):
            return ("note: that click did NOT visibly change the page (same URL and title, no new dialog, same "
                    "elements). The element may be inert or need a different trigger — do NOT just click it again; "
                    "try a different element, scroll, or browser_read to re-check.\n\n")
    except Exception:
        pass
    return ""


def _type_note(ref, readback, text: str) -> str:
    """A short self-correction line prepended to the snapshot after a type action.
    If the typed text isn't in the element afterwards, the ref was almost certainly a button/label,
    not a text field — tell the brain plainly so it stops typing into the wrong thing.
    Compared whitespace-insensitively and both ways, so a field that reformats input (phone, trims) isn't a false miss."""
    text = str(text or "")
    if not text or readback is None:
        return ""
    rb_display = str(readback)
    strip = lambda s: _re.sub(r"\s+", "", str(s)).lower()
    t, rb = strip(text), strip(readback)
    probe = t[:15]
    if probe and (probe in rb or (rb and rb[:15] in t)):
        return f"✓ Your text landed in [{ref}] — it now shows: \"{rb_display[:140]}\"\n\n"
    return (f"⚠️ Your text did NOT land in [{ref}] (it still shows \"{rb_display[:60]}\"). That element is almost "
            f"certainly a BUTTON or label, not a text field. Re-read the page and type into the real text box / "
            f"textarea / contenteditable editor (look for role=textbox or a placeholder) — do NOT retype into [{ref}].\n\n")


def chrome_path():
    return next((p for p in CHROME_PATHS if p.is_file()), None)


class Browser:
    """All Playwright calls run on one dedicated thread (the sync API isn't allowed on the asyncio loop)"""

    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="chotuu-browser")
        self._pw = self._browser = self._page = None
        self._lock = threading.Lock()

    # ---------- plumbing (browser thread only)
    def _cdp_up(self) -> bool:
        try:
            return requests.get(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=1).ok
        except requests.RequestException:
            return False

    def _ensure(self):
        if self._browser and self._browser.is_connected():
            return
        if not self._cdp_up():
            exe = chrome_path()
            if not exe:
                raise RuntimeError("Google Chrome isn't installed")
            PROFILE_DIR.mkdir(parents=True, exist_ok=True)
            subprocess.Popen([str(exe), f"--remote-debugging-port={CDP_PORT}", "--remote-debugging-address=127.0.0.1",
                              f"--user-data-dir={PROFILE_DIR}", "--no-first-run", "--no-default-browser-check",
                              "about:blank"])
            for _ in range(30):
                if self._cdp_up():
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Chotuu's Chrome didn't start")
        from playwright.sync_api import sync_playwright
        if not self._pw:
            self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}")
        ctx = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
        ctx.on("page", self._on_new_page)
        pages = [p for p in ctx.pages if not p.is_closed()]
        self._page = pages[-1] if pages else ctx.new_page()

    def _on_new_page(self, page):
        self._page = page  # "apply on company site" and similar open new tabs: follow them

    def _current(self):
        self._ensure()
        if self._page is None or self._page.is_closed():
            ctx = self._browser.contexts[0]
            pages = [p for p in ctx.pages if not p.is_closed()]
            self._page = pages[-1] if pages else ctx.new_page()
        return self._page

    def _el(self, ref):
        loc = self._current().locator(f'[data-chotuu-ref="{int(ref)}"]')
        if loc.count() == 0:
            raise ValueError(f"element [{ref}] not found: the page changed. Call browser_read to get fresh numbers")
        return loc.first

    def _settle(self):
        page = self._current()
        try:
            page.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:
            pass
        page.wait_for_timeout(900)

    def _snapshot(self) -> dict:
        self._settle()
        return self._current().evaluate(SNAPSHOT_JS)

    # ---------- actions (browser thread only)
    def _do(self, action: str, args: dict) -> str:
        page = self._current()
        note = ""
        if action == "url":  # cheap check of where we are (no snapshot)
            return f"{page.url} {page.title()}"
        if action == "open":
            url = str(args.get("url", ""))
            if not url.startswith(("http://", "https://")):
                url = "https://" + url
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
        elif action == "read":
            pass
        elif action == "find":
            self._settle()
            return _find_note(args.get("text", ""), self._current().evaluate(FIND_JS, str(args.get("text", ""))))
        elif action == "click":
            before = self._current().evaluate(SIG_JS)
            self._el(args["ref"]).click(timeout=10000)
            snap = self._describe(self._snapshot())
            try:
                after = self._current().evaluate(SIG_JS)
            except Exception:
                after = None
            return _click_note(before, after) + snap
        elif action == "type":
            el = self._el(args["ref"])
            if (el.get_attribute("type") or "").lower() == "password":
                raise PermissionError("Chotuu never types passwords. Ask the user to log in themselves")
            text = str(args.get("text", ""))
            el.fill(text, timeout=10000)
            if args.get("enter"):
                el.press("Enter")
            if text:
                try:
                    rb = el.evaluate("e => { const v = (e.value != null && e.value !== '') ? e.value : "
                                     "(e.innerText || e.textContent || ''); return (v || '').replace(/\\s+/g,' ').trim().slice(0,200); }")
                except Exception:
                    rb = None
                note = _type_note(args["ref"], rb, text)
        elif action == "type_password":  # ONLY a vault-generated sign-up password (never his real password)
            self._el(args["ref"]).fill(str(args.get("text", "")), timeout=10000)
        elif action == "select":
            el, choice = self._el(args["ref"]), str(args.get("option", ""))
            try:
                el.select_option(label=choice, timeout=5000)
            except Exception:
                el.select_option(value=choice, timeout=5000)
        elif action == "check":
            el = self._el(args["ref"])
            el.check(timeout=8000) if args.get("checked", True) else el.uncheck(timeout=8000)
        elif action == "upload":
            self._el(args["ref"]).set_input_files(str(args["path"]), timeout=15000)
        elif action == "press":
            page.keyboard.press(str(args.get("key", "Enter")))
        elif action == "scroll":
            page.mouse.wheel(0, 900 if args.get("direction", "down") == "down" else -900)
        elif action == "back":
            page.go_back(timeout=20000)
        elif action == "newtab":
            url = str(args.get("url", ""))
            if not url.startswith(("http://", "https://")):
                url = "https://" + url
            self._page = self._browser.contexts[0].new_page()
            self._page.goto(url, wait_until="domcontentloaded", timeout=45000)
        elif action == "closetab":
            ctx = self._browser.contexts[0]
            pages = [p for p in ctx.pages if not p.is_closed()]
            i = int(args.get("index", args.get("switch", 0)))
            if 0 <= i < len(pages):
                pages[i].close()
            left = [p for p in ctx.pages if not p.is_closed()]
            self._page = left[-1] if left else ctx.new_page()
        elif action == "tabs":
            ctx = self._browser.contexts[0]
            pages = [p for p in ctx.pages if not p.is_closed()]
            if args.get("switch") is not None:
                self._page = pages[int(args["switch"])]
                self._page.bring_to_front()
            else:
                return "\n".join(f"{i}: {p.title()[:60]} | {p.url[:100]}" + (" (current)" if p == self._page else "")
                                 for i, p in enumerate(pages))
        else:
            raise ValueError(f"unknown browser action {action}")
        return note + self._describe(self._snapshot())

    @staticmethod
    def _describe(s: dict) -> str:
        head = f"PAGE: {s['title'][:100]}\nURL: {s['url'][:200]}"
        if s.get("captcha"):
            head += "\n⚠️ A CAPTCHA is showing. Do NOT try to solve it: use ask_user to have the user solve it."
        if s.get("dialog"):
            head += "\n(A pop-up dialog is open: only its contents are listed)"
        return (f"{head}\n\nTEXT:\n{s['text']}\n\nELEMENTS (use the number as ref):\n" + "\n".join(s["elements"])
                + ("\n…more elements below: scroll to see them" if len(s["elements"]) >= MAX_ELEMENTS else ""))

    def element_label(self, ref) -> str:
        """Text of an element, to decide whether a click needs approval (browser thread)"""
        el = self._el(ref)
        return " ".join(str(el.evaluate("e => (e.getAttribute('aria-label') || e.innerText || e.value || '')")).split())[:120]

    # ---------- async entry points
    async def run(self, action: str, args: dict) -> str:
        import asyncio
        return await asyncio.get_running_loop().run_in_executor(self.pool, self._do, action, args)

    async def label(self, ref) -> str:
        import asyncio
        return await asyncio.get_running_loop().run_in_executor(self.pool, self.element_label, ref)



# ====================================================================== YOUR own Chrome (via the Chotuu Bridge extension)
KEYS = {  # key -> (code, windowsVirtualKeyCode)
    "Enter": ("Enter", 13), "Escape": ("Escape", 27), "Tab": ("Tab", 9), "Backspace": ("Backspace", 8),
    "ArrowDown": ("ArrowDown", 40), "ArrowUp": ("ArrowUp", 38), "ArrowLeft": ("ArrowLeft", 37),
    "ArrowRight": ("ArrowRight", 39), "PageDown": ("PageDown", 34), "PageUp": ("PageUp", 33), "Space": ("Space", 32),
    "Delete": ("Delete", 46), "Home": ("Home", 36), "End": ("End", 35),
}
_EL = "document.querySelector('[data-chotuu-ref=\"%d\"]')"


class OwnChrome:
    """Same actions as Browser, carried out in your normal Chrome (with your logins), in tabs Chotuu opens itself"""

    def __init__(self):
        from services.chrome_bridge import bridge
        self.bridge = bridge

    async def _eval(self, js: str):
        return await self.bridge.call("eval", {"expr": js})

    async def _cdp(self, method: str, params: dict = None):
        return await self.bridge.call("cdp", {"method": method, "params": params or {}})

    async def _need(self, ref) -> int:
        ref = int(ref)
        if not await self._eval(f"!!{_EL % ref}"):
            raise ValueError(f"element [{ref}] not found: the page changed. Call browser_read to get fresh numbers")
        return ref

    async def _key(self, key: str):
        code, vk = KEYS.get(key, (key, ord(key[0].upper()) if len(key) == 1 else 0))
        text = "\r" if key == "Enter" else (" " if key == "Space" else (key if len(key) == 1 else ""))
        for kind in ("keyDown", "keyUp"):
            p = {"type": kind, "key": " " if key == "Space" else key, "code": code, "windowsVirtualKeyCode": vk}
            if kind == "keyDown" and text:
                p["text"] = text
            await self._cdp("Input.dispatchKeyEvent", p)

    async def _click(self, ref: int):
        pos = await self._eval(f"""(() => {{ const e = {_EL % ref}; e.scrollIntoView({{block: 'center', inline: 'center'}});
            const r = e.getBoundingClientRect(); const x = r.left + r.width / 2, y = r.top + r.height / 2;
            const hit = document.elementFromPoint(x, y); return {{x, y, ok: !!hit && (hit === e || e.contains(hit) || hit.contains(e))}}; }})()""")
        if pos and pos.get("ok"):  # a real mouse click (works with React and friends)
            for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
                await self._cdp("Input.dispatchMouseEvent", {"type": kind, "x": pos["x"], "y": pos["y"], "button": "left",
                                                             "clickCount": 1 if kind != "mouseMoved" else 0})
        else:  # covered by something (sticky header…): click it directly
            await self._eval(f"{_EL % ref}.click()")

    async def _snapshot(self) -> str:
        await self.bridge.call("wait", {"timeout": 8000, "settle": 900})
        return Browser._describe(await self._eval(f"({SNAPSHOT_JS})()"))

    async def _type_readback(self, ref):
        try:
            return await self._eval(READBACK_JS % (_EL % int(ref)))
        except Exception:
            return None

    async def run(self, action: str, args: dict) -> str:
        note = ""
        if action == "url":
            info = await self.bridge.call("info")
            return f"{info.get('url', '')} {info.get('title', '')}"
        if action == "open":
            url = str(args.get("url", ""))
            if not url.startswith(("http://", "https://")):
                url = "https://" + url
            await self.bridge.call("navigate", {"url": url}, timeout=60)
        elif action == "read":
            pass
        elif action == "find":
            await self.bridge.call("wait", {"timeout": 8000, "settle": 500})
            matches = await self._eval(f"({FIND_JS})({json.dumps(str(args.get('text', '')))})")
            return _find_note(args.get("text", ""), matches)
        elif action == "click":
            ref = await self._need(args["ref"])
            before = await self._eval(SIG_JS)
            await self._click(ref)
            snap = await self._snapshot()
            try:
                after = await self._eval(SIG_JS)
            except Exception:
                after = None
            return _click_note(before, after) + snap
        elif action == "type":
            ref = await self._need(args["ref"])
            kind = await self._eval(f"(() => {{ const e = {_EL % ref}; e.scrollIntoView({{block: 'center'}}); e.focus();"
                                    "if (e.select) e.select(); else document.execCommand('selectAll'); return (e.type || '').toLowerCase(); })()")
            if kind == "password":
                raise PermissionError("Chotuu never types passwords. Ask the user to log in themselves")
            text = str(args.get("text", ""))
            if text:
                await self._cdp("Input.insertText", {"text": text})
            else:
                await self._key("Delete")
            if args.get("enter"):
                await self._key("Enter")
            if text:
                note = _type_note(ref, await self._type_readback(ref), text)
        elif action == "type_password":  # ONLY a vault-generated sign-up password (never his real password)
            ref = await self._need(args["ref"])
            await self._eval(f"(() => {{ const e = {_EL % ref}; e.scrollIntoView({{block: 'center'}}); e.focus();"
                             " if (e.select) e.select(); })()")
            text = str(args.get("text", ""))
            if text:
                await self._cdp("Input.insertText", {"text": text})
        elif action == "select":
            ref, choice = await self._need(args["ref"]), json.dumps(str(args.get("option", "")))
            ok = await self._eval(f"""(() => {{ const e = {_EL % ref}; const want = {choice}.trim().toLowerCase();
                const o = [...e.options].find(o => o.text.trim().toLowerCase() === want || o.value.toLowerCase() === want)
                       || [...e.options].find(o => o.text.trim().toLowerCase().includes(want));
                if (!o) return false; e.value = o.value; e.dispatchEvent(new Event('input', {{bubbles: true}}));
                e.dispatchEvent(new Event('change', {{bubbles: true}})); return true; }})()""")
            if not ok:
                raise ValueError(f"option {args.get('option')!r} not found in that dropdown")
        elif action == "check":
            ref = await self._need(args["ref"])
            state = await self._eval(f"(() => {{ const e = {_EL % ref}; return e.checked ?? (e.getAttribute('aria-checked') === 'true'); }})()")
            if bool(state) != bool(args.get("checked", True)):
                await self._click(ref)
        elif action == "upload":
            ref = await self._need(args["ref"])
            root = await self._cdp("DOM.getDocument", {"depth": 0})
            node = await self._cdp("DOM.querySelector", {"nodeId": root["root"]["nodeId"],
                                                         "selector": f'[data-chotuu-ref="{ref}"]'})
            await self._cdp("DOM.setFileInputFiles", {"files": [str(args["path"])], "nodeId": node["nodeId"]})
        elif action == "press":
            await self._key(str(args.get("key", "Enter")))
        elif action == "scroll":
            size = await self._eval("({w: innerWidth, h: innerHeight})")
            await self._cdp("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": size["w"] / 2, "y": size["h"] / 2,
                                                         "deltaX": 0, "deltaY": 900 if args.get("direction", "down") == "down" else -900})
        elif action == "back":
            await self.bridge.call("back", timeout=30)
        elif action == "newtab":  # open a URL in a NEW tab (keeps the others); up to 10 load in parallel
            url = str(args.get("url", ""))
            if not url.startswith(("http://", "https://")):
                url = "https://" + url
            res = await self.bridge.call("new_tab", {"url": url}, timeout=60)
            idx = res.get("index") if isinstance(res, dict) else "?"
            tabs = await self.bridge.call("tabs")
            listing = "\n".join(f"{t['index']}: {str(t['title'])[:55]} | {str(t['url'])[:90]}" + (" (current)" if t["current"] else "")
                                for t in tabs)
            return (f"Opened {url} in a new tab (index {idx}). It loads in the background — switch to it with browser_tabs "
                    f"when you're ready to work on it.\nOpen tabs now:\n{listing}")
        elif action == "closetab":
            await self.bridge.call("close_tab", {"index": int(args.get("index", args.get("switch", 0)))})
            tabs = await self.bridge.call("tabs")
            return "Closed that tab. Open tabs now:\n" + ("\n".join(
                f"{t['index']}: {str(t['title'])[:55]} | {str(t['url'])[:90]}" for t in tabs) or "none")
        elif action == "tabs":
            if args.get("switch") is not None:
                await self.bridge.call("switch", {"index": int(args["switch"])})
            else:
                tabs = await self.bridge.call("tabs")
                return "\n".join(f"{t['index']}: {str(t['title'])[:60]} | {str(t['url'])[:100]}" + (" (current)" if t["current"] else "")
                                 for t in tabs) or "no Chotuu tabs open"
        else:
            raise ValueError(f"unknown browser action {action}")
        return note + await self._snapshot()

    async def label(self, ref) -> str:
        js = f"(() => {{ const e = {_EL % int(ref)}; return e ? (e.getAttribute('aria-label') || e.innerText || e.value || '') : ''; }})()"
        return " ".join(str(await self._eval(js) or "").split())[:120]


# ====================================================================== which Chrome?
def _chrome_running() -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq chrome.exe", "/NH"], capture_output=True, text=True,
                             timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        return "chrome.exe" in out
    except Exception:
        return False


class BrowserChoice:
    """data/butler.json "browser": "own" (default: YOUR Chrome via the Chotuu Bridge extension) or "chotuu"
    (Chotuu's separate Chrome profile). "own" starts your Chrome if it's closed and waits for the extension."""

    def __init__(self):
        self.chotuu = Browser()
        self.own = OwnChrome()

    async def _pick(self):
        import asyncio
        from services import butler_tools
        cfg = butler_tools.config()
        if cfg.get("browser", "own") != "own":
            return self.chotuu
        if not self.own.bridge.connected:
            exe = chrome_path()
            if exe and not _chrome_running():
                subprocess.Popen([str(exe)])  # your normal Chrome, your profile, your logins
            for _ in range(40):
                if self.own.bridge.connected:
                    break
                await asyncio.sleep(0.5)
        if self.own.bridge.connected:
            return self.own
        if cfg.get("browser_fallback_to_chotuu_chrome"):
            return self.chotuu
        raise ConnectionError("Your Chrome isn't connected to Chotuu. Check the 'Chotuu Bridge' extension is installed "
                              "and on in Chrome (see docs/modules/12-butler-and-autopilot.md), then try again. "
                              "Or set \"browser\": \"chotuu\" in data/butler.json to use Chotuu's own Chrome window.")

    async def run(self, action: str, args: dict) -> str:
        return await (await self._pick()).run(action, args)

    async def label(self, ref) -> str:
        return await (await self._pick()).label(ref)


browser = BrowserChoice()