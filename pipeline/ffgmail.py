"""Gmail helpers via Firefox (WebDriver BiDi :9333), candidate's address only (signed in at /mail/u/0/ in Firefox; checked through the tab title).
Own background tab, only that tab is navigated/closed. Chrome Gmail is never opened. Reuses ffmail.open_session.
  python ffgmail.py search --q "<gmail query>" [--n 10]
  python ffgmail.py read   --q "<query>" [--i 0]
  python ffgmail.py links  --q "<query>" --match <regex>
"""
import asyncio
import re
import sys
import urllib.parse

JUNK_LINK = r"unsubscribe|google\.com/(intl|mail|accounts)|accounts\.google|support\.google|mail\.google\.com|^mailto:|^javascript:|privacy|policies\.google"


def filter_links(links, match=None, junk=JUNK_LINK):
    """Dedupe (keep first occurrence order), drop Gmail/unsubscribe junk, keep links matching `match` (regex) when given."""
    out, seen = [], set()
    for l in links or []:
        l = (l or "").strip()
        if not l or l in seen or re.search(junk, l, re.I):
            continue
        if match and not re.search(match, l, re.I):
            continue
        seen.add(l)
        out.append(l)
    return out


def fmt_row(r):
    """One search-result line from the row dict {from, subj, date, snip}."""
    s = f"{(r.get('date') or '?')[:24]} | {(r.get('from') or '?')[:28]} | {(r.get('subj') or r.get('snip') or '?')[:90]}"
    return re.sub(r"\s+", " ", s)


ROWS_JS = """JSON.stringify([...document.querySelectorAll('div[role=main] tr.zA')].map(r => ({
  from: ((r.querySelector('.yW') || {}).innerText || '').trim(), subj: ((r.querySelector('.bog') || {}).innerText || '').trim(),
  date: (r.querySelector('td.xW span') || {}).title || ((r.querySelector('td.xW') || {}).innerText || '').trim(),
  snip: (r.innerText || '').replace(/\\s+/g, ' ').slice(0, 120)})))"""
CLICK_ROW_JS = "(() => {{ const r = document.querySelectorAll('div[role=main] tr.zA')[{i}]; if (!r) return null; r.scrollIntoView({{block:'center'}}); const b = r.getBoundingClientRect(); return [b.x + b.width * 0.5, b.y + b.height / 2]; }})()"
HDR_JS = """JSON.stringify({subj: (document.querySelector('h2.hP') || {}).innerText, from: [...document.querySelectorAll('span.gD')].slice(-1).map(e => (e.getAttribute('email') || '') + ' ' + e.innerText)[0],
  date: [...document.querySelectorAll('span.g3')].slice(-1).map(e => e.title || e.innerText)[0]})"""
ALL_LINKS_JS = """JSON.stringify([...document.querySelectorAll('div[role=main] div.a3s a[href]')].map(a => a.href))"""
EXPAND_JS = """[...document.querySelectorAll('[aria-label="Expandir todas"], [aria-label="Expand all"]')].forEach(e => e.click())"""
EMPTY_JS = "/Nenhuma mensagem|No messages matched|Nenhuma conversa/.test((document.querySelector('div[role=main]') || {}).innerText || '')"


async def session(q, fn):
    from ffmail import open_session, BASE, ME  # lazy: the pure helpers above import without websockets/Firefox
    from ff import _val, new_tab
    ws, b = await open_session()
    ctx = None
    try:
        ctx = await new_tab(b, True)

        async def ev(expr):
            r = await b.call("script.evaluate", expression=expr, target={"context": ctx}, awaitPromise=True, resultOwnership="none")
            return None if r.get("type") == "exception" else _val(r["result"])

        async def click(x, y):
            await b.call("input.performActions", context=ctx, actions=[{"type": "pointer", "id": "m", "actions": [
                {"type": "pointerMove", "x": int(x), "y": int(y)}, {"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}]}])

        await b.call("browsingContext.navigate", context=ctx, url=BASE + "#search/" + urllib.parse.quote(q), wait="complete")
        ok, title = False, ""
        for _ in range(20):
            await asyncio.sleep(1.5)
            title = await ev("document.title") or ""
            href = await ev("location.href") or ""
            if "accounts.google.com" in href:
                print("MAIL: Gmail is not signed in in Firefox (Google login page). Nothing read.")
                return
            if ME in title.lower():
                if await ev("document.querySelectorAll('div[role=main] tr.zA').length > 0") or await ev(EMPTY_JS):
                    ok = True
                    break
        if not ok:
            print("MAIL: could not confirm " + ME + " in Firefox (title=" + title[:12] + ") or the search never loaded. Nothing read.")
            return
        await fn(ev, click)
    finally:
        try:
            if ctx:
                await b.call("browsingContext.close", context=ctx)
            await b.call("session.end")
        except Exception:
            pass
        await ws.close()


async def do_search(q, n):
    import json

    async def fn(ev, click):
        rows = json.loads(await ev(ROWS_JS) or "[]")
        print(f"{len(rows)} thread(s) for {q!r}" if rows else f"no messages for {q!r}")
        for i, r in enumerate(rows[:n]):
            print(f"{i}: {fmt_row(r)}")
    await session(q, fn)


async def open_row(ev, click, i):
    p = await ev(CLICK_ROW_JS.format(i=i))
    if not p:
        return False
    await click(*p)
    await asyncio.sleep(4)
    return True


async def do_read(q, i):
    import json

    async def fn(ev, click):
        from ffmail import BODY_JS
        if not await open_row(ev, click, i):
            print(f"no row {i} for {q!r}")
            return
        body = ""
        for _ in range(8):
            body = await ev(BODY_JS) or ""
            if body:
                break
            await asyncio.sleep(1.5)
        if not body:
            print("MAIL: opened the message but could not read its body")
            return
        hdr = json.loads(await ev(HDR_JS) or "{}")
        text, _, links = body.partition("@@LINKS@@")
        print(f"SUBJECT: {hdr.get('subj')} | FROM: {hdr.get('from')} | DATE: {hdr.get('date')}")
        print(re.sub(r"\n{3,}", "\n\n", text).strip()[:3000])
        ls = filter_links(links.split(chr(10)))
        print("LINKS:" + ("" if ls else " none"))
        for l in ls[:15]:
            print("  " + l[:300])
    await session(q, fn)


async def do_links(q, match):
    import json

    async def fn(ev, click):
        if not await open_row(ev, click, 0):
            print(f"no thread for {q!r}")
            return
        await ev(EXPAND_JS)  # expand every message of the thread (collapsed ones hold no body in the DOM)
        await asyncio.sleep(3)
        ls = filter_links(json.loads(await ev(ALL_LINKS_JS) or "[]"), match)
        print(f"{len(ls)} link(s) matching {match!r} (document order: newest last)")
        for l in ls[-15:]:
            print(l[:2000])  # verification tokens run past 400 chars (EPAM 2026-11-22)
    await session(q, fn)


def main(argv):
    import argparse
    a = argparse.ArgumentParser()
    a.add_argument("sub", choices=["search", "read", "links"])
    a.add_argument("--q", required=True)
    a.add_argument("--n", type=int, default=10)
    a.add_argument("--i", type=int, default=0)
    a.add_argument("--match", default="")
    x = a.parse_args(argv)
    sys.path.insert(0, __file__.rsplit("\\", 1)[0])
    sys.stdout.reconfigure(encoding="utf-8")
    if x.sub == "links" and not x.match:
        sys.exit("links needs --match <regex>")
    try:
        asyncio.run(do_search(x.q, x.n) if x.sub == "search" else do_read(x.q, x.i) if x.sub == "read" else do_links(x.q, x.match))
    except Exception as e:  # keep the output short for agents
        print("MAIL: " + type(e).__name__ + ": " + str(e)[:160])


if __name__ == "__main__":
    main(sys.argv[1:])
