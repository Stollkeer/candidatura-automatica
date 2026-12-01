"""Gmail verification code via Firefox (WebDriver BiDi :9333). The candidate's Gmail (config/profile.json 'email') is signed in at /mail/u/0/ in Firefox.
Own session, own NEW tab (created in the background); only that tab is ever navigated or closed. Prints only CODE:/LINK: lines.
  python ffmail.py SENDER [MINUTES]
"""
import asyncio
import json
import re
import sys
import time
import urllib.parse

import websockets

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
from ff import Bidi, _val, WS, new_tab  # noqa: E402  (ff.py's main() is guarded; nothing runs on import)

import json as _json
import os as _os
ME = _json.load(open(_os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "config", "profile.json"), encoding="utf-8"))["email"].lower()
BASE = "https://mail.google.com/mail/u/0/"
BODY_JS = """(() => { const m = [...document.querySelectorAll('div.a3s')].filter(e => e.getBoundingClientRect().height > 0).pop();
  if (!m) return ''; const links = [...m.querySelectorAll('a[href]')].map(a => a.href).join(String.fromCharCode(10));
  return m.innerText + '@@LINKS@@' + links; })()"""


async def open_session():
    last = None
    for _ in range(6):  # BiDi may refuse a second session while another agent's call is open
        try:
            ws = await websockets.connect(WS, max_size=50_000_000)
            b = Bidi(ws)
            await b.call("session.new", capabilities={})
            return ws, b
        except Exception as e:
            last = e
            await asyncio.sleep(4)
    raise RuntimeError("Firefox BiDi busy/unreachable after retries: " + str(last)[:120])


async def run(sender, minutes):
    ws, b = await open_session()
    ctx = None
    try:
        ctx = await new_tab(b, True)

        async def ev(expr):
            r = await b.call("script.evaluate", expression=expr, target={"context": ctx}, awaitPromise=True, resultOwnership="none")
            return None if r.get("type") == "exception" else _val(r["result"])

        await b.call("browsingContext.navigate", context=ctx, url=BASE + "#inbox", wait="complete")
        ok = False
        for _ in range(20):
            await asyncio.sleep(1.5)
            href, title = await ev("location.href"), (await ev("document.title") or "")
            if href and "accounts.google.com" in href:
                print("MAIL: Gmail is not signed in in Firefox (Google login page). Nothing read.")
                return
            if ME in title.lower():
                ok = True
                break
        if not ok:
            print("MAIL: could not confirm the signed-in address is " + ME + " in Firefox u/0 (title=" + (title or "")[:12] + "). Nothing read.")
            return
        after = int(time.time()) - minutes * 60
        await b.call("browsingContext.navigate", context=ctx, url=BASE + "#search/" + urllib.parse.quote(f"from:{sender} after:{after}"), wait="complete")
        row = "document.querySelector('div[role=main] tr.zA')"
        found = False
        for _ in range(10):
            await asyncio.sleep(1.5)
            if await ev(f"!!({row})"):
                found = True
                break
        if not found:
            print(f"MAIL: no message from {sender!r} in the last {minutes} min")
            return
        x, y = await ev(f"(() => {{ const r = ({row}).getBoundingClientRect(); return [r.x + r.width * 0.5, r.y + r.height / 2]; }})()")
        await b.call("input.performActions", context=ctx, actions=[{"type": "pointer", "id": "m", "actions": [
            {"type": "pointerMove", "x": int(x), "y": int(y)}, {"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}]}])
        body = ""
        for _ in range(8):
            await asyncio.sleep(1.5)
            body = await ev(BODY_JS) or ""
            if body:
                break
        if not body:
            print("MAIL: opened the message but could not read its body")
            return
        text, _, links = body.partition("@@LINKS@@")
        code = None
        for pat in (r"(?:code|c[oó]digo|pin|otp|verification|verifica[cç][aã]o)[^\d\n]{0,40}\b(\d{4,8})\b", r"\b(\d{6})\b", r"\b(\d{4,8})\b"):
            m = re.search(pat, text, flags=re.I)
            if m:
                code = m.group(1)
                break
        link = next((l for l in links.split(chr(10)) if re.search(r"verif|confirm|activat|validate|token|magic|signin|sign-in|code=", l, re.I)
                     and not re.search(r"unsubscribe|google\.com/(intl|mail)|privacy", l, re.I)), None)
        print("CODE: " + code if code else "CODE: none")
        print("LINK: " + link[:400] if link else "LINK: none")
    finally:
        try:
            if ctx:
                await b.call("browsingContext.close", context=ctx)  # only the tab this call created
            await b.call("session.end")
        except Exception:
            pass
        await ws.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(run(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 20))
