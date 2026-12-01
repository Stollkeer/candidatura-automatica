# Exec'd first inside browser-harness (DEFAULT daemon, so no new Chrome "Allow" prompt). The daemon's "current tab" is shared by
# every agent session; this pins ONE tab of ours instead. Every helper (js, click_at_xy, press_key,
# capture_screenshot, switch_tab...) goes through helpers._send, so wrapping that one function is enough:
#   - page commands carry our own session id, never the daemon's current one;
#   - switch_tab moves only OUR pin, never the daemon's tab;
#   - other tabs are invisible, and attaching, activating or closing one is refused;
#   - our tab gone = stop (never carry on in somebody else's tab).
# State: pin.json. AP_PIN = pin name (default "main"); AP_PIN_NEW: "1" a new tab may be created, "fresh" always a new one,
# "lazy" go on without a tab (listing / adopting only), anything else = the tab must exist.
# Ad hoc scripts: exec(open(r"...\pin.py", encoding="utf-8").read()) first, with AP_PIN_NEW=1 in the environment.
import atexit as _atexit
import os as _os
import sys as _sys
import time as _time

import browser_harness.helpers as _H

_PIPE = _os.environ["AP_PIPE"]
_PROFILE = ""  # Chrome profile folder, e.g. "Profile 1"; "" = any
if _PIPE not in _sys.path:
    _sys.path.insert(0, _PIPE)
import locks as _locks

_PIN_STATE = _os.path.join(_PIPE, "pin.json")


class Pin:
    def __init__(self, raw, name, state=_PIN_STATE, profile=_PROFILE):
        self.raw, self.name, self.state, self.profile = raw, name, state, profile
        self.sid = self.tid = self.ctx = None
        self.parent, self.sessions = {}, []

    # ---- raw (browser level) ----
    def call(self, method, sid=None, **params):
        return self.raw({"method": method, "params": params, "session_id": sid}).get("result", {})

    def targets(self):
        return self.call("Target.getTargets")["targetInfos"]

    def pages(self):
        return {t["targetId"]: t for t in self.targets() if t["type"] == "page"}

    def attach(self, tid):
        sid = self.call("Target.attachToTarget", targetId=tid, flatten=True)["sessionId"]
        self.sessions.append(sid)
        return sid

    # ---- state ----
    def load(self):
        st = {}

        def rd(d):
            st.update(d.get(self.name) or {})
        _locks.update_json(self.state, rd)
        self.tid, self.ctx, self.parent = st.get("tid"), st.get("ctx"), st.get("parent") or {}

    def save(self):
        _locks.update_json(self.state, lambda d: d.__setitem__(self.name, {"tid": self.tid, "ctx": self.ctx, "parent": self.parent}))

    # ---- which Chrome profile ----
    def profile_of(self, ctx):
        """Profile folder name of a browser context, read from chrome://version in a throwaway background tab."""
        tid = self.call("Target.createTarget", url="chrome://version/", browserContextId=ctx, background=True)["targetId"]
        try:
            sid = self.attach(tid)
            for _ in range(25):
                r = self.call("Runtime.evaluate", sid, returnByValue=True,
                              expression="(document.getElementById('profile_path')||{}).innerText||''")
                v = (r.get("result") or {}).get("value")
                if v:
                    return v.replace("/", "\\").rstrip("\\").split("\\")[-1]
                _time.sleep(0.2)
            return "?"
        finally:
            self.call("Target.closeTarget", targetId=tid)

    def context(self):
        """Our profile's browser context. Ids change when Chrome restarts; other profiles are never opened to look."""
        live = {t.get("browserContextId") for t in self.targets()}
        if self.ctx in live:
            return self.ctx
        ctx = self.call("Target.getBrowserContexts").get("defaultBrowserContextId")
        if self.profile:
            got = self.profile_of(ctx)
            if got != self.profile:
                raise SystemExit(f"PIN: Chrome's active profile is {got!r}, not {self.profile!r}: click a window of the right profile once, then retry")
        return ctx

    # ---- our tab ----
    def create(self):
        self.ctx = self.context()
        return self.call("Target.createTarget", url="about:blank", browserContextId=self.ctx, background=True)["targetId"]

    def use(self, tid, sid=None):
        self.tid, self.sid = tid, sid or self.attach(tid)
        for d in ("Page", "DOM", "Runtime"):
            self.call(d + ".enable", self.sid)
        try:  # the tab stays in the background: the page must still think it is visible and focused
            self.call("Emulation.setFocusEmulationEnabled", self.sid, enabled=True)
            # and it must render: without a screencast a background tab gets 1 frame/s and screenshots time out (measured 11-25)
            self.call("Page.startScreencast", self.sid, format="jpeg", quality=10, maxWidth=100, maxHeight=100, everyNthFrame=1000)
        except Exception:
            pass
        self.save()

    def bind(self, new=""):
        self.load()
        pages = self.pages()
        was, seen = self.tid, set()
        while self.tid and self.tid not in pages and self.tid not in seen:  # a closed popup goes back to the tab that opened it
            seen.add(self.tid)
            self.tid = self.parent.get(self.tid)
        if self.tid not in pages or (self.ctx and pages[self.tid].get("browserContextId") != self.ctx):
            self.tid = None
        self.parent = {k: v for k, v in self.parent.items() if k in pages}
        if new == "fresh" or (new == "1" and not self.tid):
            self.use(self.create())
        elif self.tid:
            if was != self.tid:
                print("PIN: the popup closed; back on " + pages[self.tid]["url"][:110])
            self.use(self.tid)
        elif new != "lazy":
            raise SystemExit("PIN: our tab is gone (closed, or Chrome restarted): run `open --url ...`, or `tabs --url PART` to take an open tab")

    def family(self):
        """Our tab, the tabs it came from, its popups, and its iframes."""
        ids, t = set(), self.tid
        while t and t not in ids:
            ids.add(t)
            t = self.parent.get(t)
        infos, grown = self.targets(), True
        while grown:
            grown = False
            for x in infos:
                i = x["targetId"]
                up = x.get("openerId") if x["type"] == "page" else x.get("parentFrameId") if x["type"] == "iframe" else None
                if i not in ids and (up in ids or (x["type"] == "page" and self.parent.get(i) in ids)):
                    ids.add(i)
                    grown = True
        return [x for x in infos if x["targetId"] in ids]

    def own(self, tid):
        return any(x["targetId"] == tid for x in self.family())

    # ---- deliberate: take over a tab that is already open ----
    def context_pages(self):
        ctx = self.context()
        return [t for t in self.pages().values() if t.get("browserContextId") == ctx]

    def adopt(self, part):
        hits = [t for t in self.context_pages() if part in t["url"]]
        if len(hits) != 1:
            print(f"PIN: {len(hits)} tabs match {part!r}" + "".join("\n  " + t["targetId"][:8] + " " + t["url"][:110] for t in hits))
            return False
        self.ctx = hits[0]["browserContextId"]
        self.use(hits[0]["targetId"])
        return True

    # ---- the wrapper ----
    def send(self, req, *a, **k):
        meta, m = req.get("meta"), req.get("method") or ""
        if meta == "session":
            return {"session_id": self.sid}
        if meta == "current_tab":
            info = self.call("Target.getTargetInfo", targetId=self.tid)["targetInfo"]
            return {"targetId": info["targetId"], "url": info.get("url", ""), "title": info.get("title", "")}
        if meta == "set_session":  # switch_tab / new_tab: move our pin, leave the daemon alone
            new, old, up = req.get("target_id"), self.tid, self.tid
            while up and up != new:
                up = self.parent.get(up)
            if up != new:
                self.parent[new] = old
            self.sessions.append(req["session_id"])
            self.use(new, req["session_id"])
            return {"session_id": self.sid}
        if meta == "drain_events":
            r = self.raw(req, *a, **k)
            return dict(r, events=[e for e in r["events"] if e.get("session_id") == self.sid])
        if meta:
            return self.raw(req, *a, **k)
        if m.startswith("Target."):
            p = dict(req.get("params") or {})
            if m in ("Target.attachToTarget", "Target.activateTarget", "Target.closeTarget") and not self.own(p.get("targetId")):
                raise RuntimeError("PIN: refused " + m + ": not our tab")
            if m == "Target.createTarget":
                p["browserContextId"], p["background"] = self.context(), True
            r = self.raw(dict(req, params=p), *a, **k)
            if m == "Target.getTargets":
                r = {"result": dict(r["result"], targetInfos=self.family())}
            elif m == "Target.createTarget":
                self.parent[r["result"]["targetId"]] = self.tid
                self.save()
            return r
        if not req.get("session_id"):
            if not self.sid:
                raise RuntimeError("PIN: no tab pinned")
            req = dict(req, session_id=self.sid)
        return self.raw(req, *a, **k)

    def detach(self):
        for s in self.sessions:
            try:
                self.call("Target.detachFromTarget", sessionId=s)
            except Exception:
                pass


def pin_adopt(part):
    return PIN.adopt(part)


def pin_tabs():
    return [(("* " if t["targetId"] == PIN.tid else "  ") + t["targetId"][:8], t["url"][:110]) for t in PIN.context_pages()]


if not _os.environ.get("AP_PIN_TEST"):
    PIN = Pin(_H._send, _os.environ.get("AP_PIN") or "main")
    _atexit.register(PIN.detach)
    PIN.bind(_os.environ.get("AP_PIN_NEW", ""))
    _H._send = PIN.send
