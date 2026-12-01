"""Drive the user's Firefox over WebDriver BiDi (Firefox must run with --remote-debugging-port 9333).
WhatsApp Web lives in this Firefox (user, 2026-11-17). Chrome stays the browser-harness browser.

  python ff.py tabs                         list top-level tabs (index, url, title)
  python ff.py open URL [--new]             navigate the active tab (or a new tab)
  python ff.py js "expr" [--tab N]          evaluate JS in tab N (default: last used / first) and print the result
  python ff.py text [--tab N] [--n 1500]    visible text of the page
  python ff.py click X Y [--tab N]          real mouse click at CSS pixel X,Y
  python ff.py type "text" [--tab N]        type text into the focused element (key events)
  python ff.py key Enter [--tab N]          press a key (Enter, Tab, Escape, Backspace)
  python ff.py shot [--tab N]               screenshot -> prints PNG path
One BiDi session per call (session.new / session.end); the browser and its tabs are untouched otherwise.
"""
import asyncio
import base64
import json
import os
import sys

import websockets

WS = "ws://127.0.0.1:9333/session"
STATE = os.path.join(os.environ.get("TEMP", "."), "ff_state.json")
KEYS = {"Enter": "", "Tab": "", "Escape": "", "Backspace": "", "Delete": ""}


class Bidi:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def call(self, method, **params):
        self.n += 1
        mid = self.n
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            m = json.loads(await self.ws.recv())
            if m.get("id") == mid:
                if m.get("type") == "error":
                    raise RuntimeError(f"{method}: {m.get('error')}: {m.get('message')}")
                return m["result"]


def _val(r):
    """BiDi RemoteValue -> python."""
    t = r.get("type")
    if t in ("string", "number", "boolean"):
        return r.get("value")
    if t in ("null", "undefined"):
        return None
    if t == "array":
        return [_val(x) for x in r.get("value", [])]
    if t == "object":
        return {k if isinstance(k, str) else _val(k): _val(v) for k, v in r.get("value", [])}
    return f"<{t}>"


async def new_tab(b, background=False):
    """New tab in the oldest NORMAL window. Without referenceContext Firefox uses the active window, and if that is a
    private window Gmail/LinkedIn look signed out (2026-11-24)."""
    tree = (await b.call("browsingContext.getTree", maxDepth=0))["contexts"]
    kw = {"referenceContext": tree[0]["context"]} if tree else {}
    return (await b.call("browsingContext.create", type="tab", background=background, **kw))["context"]


async def main(argv):
    cmd = argv[0]
    tab = None
    if "--tab" in argv:
        tab = int(argv[argv.index("--tab") + 1])
    n = int(argv[argv.index("--n") + 1]) if "--n" in argv else 1500
    async with websockets.connect(WS, max_size=50_000_000) as ws:
        b = Bidi(ws)
        await b.call("session.new", capabilities={})
        try:
            tree = (await b.call("browsingContext.getTree", maxDepth=0))["contexts"]
            if tab is None:
                st = json.load(open(STATE)) if os.path.exists(STATE) else {}
                ids = [c["context"] for c in tree]
                tab = ids.index(st["ctx"]) if st.get("ctx") in ids else 0
            ctx = tree[tab]["context"] if tree else None

            async def ev(expr):
                r = await b.call("script.evaluate", expression=expr, target={"context": ctx}, awaitPromise=True,
                                 resultOwnership="none")
                if r.get("type") == "exception":
                    raise RuntimeError(r["exceptionDetails"].get("text"))
                return _val(r["result"])

            if cmd == "tabs":
                for i, c in enumerate(tree):
                    print(i, c["url"][:110])
            elif cmd == "open":
                if "--new" in argv:
                    ctx = await new_tab(b)
                await b.call("browsingContext.navigate", context=ctx, url=argv[1], wait="complete")
                await b.call("browsingContext.activate", context=ctx)
                print("opened", argv[1][:100])
            elif cmd == "js":
                print(json.dumps(await ev(argv[1]), ensure_ascii=False)[:6000])
            elif cmd == "text":
                print((await ev("document.body.innerText") or "")[:n])
            elif cmd == "click":
                x, y = float(argv[1]), float(argv[2])
                await b.call("input.performActions", context=ctx, actions=[{"type": "pointer", "id": "m", "actions": [
                    {"type": "pointerMove", "x": int(x), "y": int(y)}, {"type": "pointerDown", "button": 0},
                    {"type": "pointerUp", "button": 0}]}])
                print("clicked", int(x), int(y))
            elif cmd in ("type", "key"):
                s = KEYS.get(argv[1], argv[1]) if cmd == "key" else argv[1]
                acts = []
                for ch in s:
                    acts += [{"type": "keyDown", "value": ch}, {"type": "keyUp", "value": ch}]
                await b.call("input.performActions", context=ctx, actions=[{"type": "key", "id": "k", "actions": acts}])
                print("typed", len(s))
            elif cmd == "files":  # files "<css selector of input[type=file]>" path1 [path2 ...]  (BiDi input.setFiles)
                r = await b.call("script.evaluate", expression=f"document.querySelector({json.dumps(argv[1])})",
                                 target={"context": ctx}, awaitPromise=False, resultOwnership="root")
                node = r["result"]
                if node.get("type") != "node":
                    raise RuntimeError("no element for " + argv[1])
                rest = argv[2:]
                paths = [p for k, p in enumerate(rest) if not p.startswith("--") and not (k and rest[k - 1] in ("--tab", "--n"))]
                await b.call("input.setFiles", context=ctx, element={"sharedId": node["sharedId"]}, files=paths)
                print("set files", len(paths))
            elif cmd == "activate":  # bring tab N to front (fixes key events lost when the window lost focus)
                await b.call("browsingContext.activate", context=ctx)
                print("activated", await ev("document.hasFocus()"))
            elif cmd == "close":  # close tab N (--tab)
                await b.call("browsingContext.close", context=ctx)
                ctx = tree[0]["context"]
                print("closed")
            elif cmd == "shot":
                data = (await b.call("browsingContext.captureScreenshot", context=ctx))["data"]
                p = os.path.join(os.environ.get("TEMP", "."), "ff_shot.png")
                open(p, "wb").write(base64.b64decode(data))
                print(p)
            json.dump({"ctx": ctx}, open(STATE, "w"))
        finally:
            await b.call("session.end")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main(sys.argv[1:]))
