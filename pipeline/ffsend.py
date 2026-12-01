"""Send one e-mail from Gmail (candidate's address, Firefox /mail/u/0/) over WebDriver BiDi, with one attachment.
Opus-only (user, 2026-11-18: e-mail-only job applications may be sent by Opus).

  python ffsend.py --draft FILE [--send]
FILE: lines "To: ...", "Subject: ...", "Attach: <absolute path>", blank line, then the body.
Without --send it fills the compose window, attaches, prints a check and leaves the tab open (dry run).
"""
import asyncio
import os
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff import Bidi, _val, WS, new_tab  # noqa: E402
import websockets  # noqa: E402

BASE = "https://mail.google.com/mail/u/0/"
from ffmail import ME  # candidate address from config/profile.json


def parse(path):
    head, _, body = open(path, encoding="utf-8").read().partition("\n\n")
    h = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in head.splitlines() if ":" in l)}
    return h["to"], h["subject"], h.get("attach", ""), body.strip() + "\n"


async def main(path, send):
    to, subj, attach, body = parse(path)
    if attach and not os.path.isfile(attach):
        sys.exit(f"attachment not found: {attach}")
    async with websockets.connect(WS, max_size=None) as ws:
        b = Bidi(ws)
        await b.call("session.new", capabilities={})
        try:
            ctx = await new_tab(b)

            async def ev(expr, own="none"):
                r = await b.call("script.evaluate", expression=expr, target={"context": ctx}, awaitPromise=True, resultOwnership=own)
                return r.get("result", {})

            url = BASE + "?" + urllib.parse.urlencode({"view": "cm", "fs": "1", "to": to, "su": subj, "body": body})
            await b.call("browsingContext.navigate", context=ctx, url=url, wait="complete")
            for _ in range(30):
                t = _val(await ev("document.title")) or ""
                if ME in t.lower():
                    break
                await asyncio.sleep(1)
            else:
                sys.exit(f"ABORT: Gmail tab is not {ME} (title: {t!r})")
            for _ in range(30):
                if _val(await ev("!!document.querySelector('input[type=file][name=Filedata]')")):
                    break
                await asyncio.sleep(1)
            if attach:
                node = await ev("document.querySelector('input[type=file][name=Filedata]')", own="root")
                await b.call("input.setFiles", context=ctx, element={"sharedId": node["sharedId"]}, files=[os.path.normpath(attach)])
                name = os.path.basename(attach)
                for _ in range(60):
                    up = _val(await ev(f"document.body.innerText.includes({name!r}) && !/Uploading|Enviando/.test(document.body.innerText)"))
                    if up:
                        break
                    await asyncio.sleep(1)
                else:
                    sys.exit("ABORT: attachment did not finish uploading")
            await asyncio.sleep(2)  # let the compose render recipients/body before checking
            first = body.strip().splitlines()[0][:40]
            ok = _val(await ev(f"(()=>{{const t=document.body.innerText; return t.includes({to!r}) && t.includes({first!r})}})()"))
            print("CHECK recipient+body on page:", ok)
            if not send:
                print("DRY RUN: compose left open")
                return
            if not ok:
                sys.exit("ABORT: recipient or body not visible in the compose window; not sent")
            # userActivation=True is required: without it Gmail ignores the scripted click (2026-11-18)
            await b.call("script.evaluate", target={"context": ctx}, awaitPromise=True, userActivation=True,
                         expression="[...document.querySelectorAll('div[role=button]')].find(e=>/^(Send|Enviar)/.test(e.getAttribute('aria-label')||'')).click()")
            for _ in range(20):
                if _val(await ev("/Message sent|Mensagem enviada/.test(document.body.innerText)")):
                    print("SENT", time.strftime("%Y-%m-%d %H:%M"))
                    break
                await asyncio.sleep(1)
            else:
                print("UNCONFIRMED: no 'Message sent' toast seen; check Sent folder")
        finally:
            await b.call("session.end")


if __name__ == "__main__":
    a = sys.argv[1:]
    asyncio.run(main(a[a.index("--draft") + 1], "--send" in a))
