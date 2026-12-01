#!/usr/bin/env python3
"""Job-alert e-mail parser (optional source). Reads the candidate's Gmail in Firefox (WebDriver BiDi :9333) through the
existing helper _work/pipeline/ffmail.py. Read-only: opens a background tab, searches, opens messages, never
sends, never clicks a job link, never touches Chrome. Refuses to read unless the signed-in address is the candidate's (config/profile.json).

Output: normalized job dicts (same shape as poll.py fetchers); url is the link found in the e-mail.
  python alerts.py [--days 3] [--max 25]      # prints the parsed jobs as JSON lines

The parsing functions (parse_*) are pure and unit-tested offline against synthetic fixtures; the layouts of live
Indeed/LinkedIn/Gupy/InfoJobs e-mails change, so check the first live run by eye and adjust the regexes here.
"""
import argparse
import asyncio
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

PIPELINE = str(Path(__file__).resolve().parent.parent / "pipeline")

SENDERS = {
    "indeed": "indeed.com",
    "linkedin": "jobalerts-noreply@linkedin.com OR jobs-listings@linkedin.com OR jobs-noreply@linkedin.com",
    "gupy": "gupy.io",
    "infojobs": "infojobs.com.br",
}

# JS run inside the opened message: subject, plain text, and every anchor with its surrounding block text.
BODY_JS = r"""(() => {
  const m = [...document.querySelectorAll('div.a3s')].filter(e => e.getBoundingClientRect().height > 0).pop();
  if (!m) return '';
  const subj = (document.querySelector('h2.hP') || {}).innerText || '';
  const anchors = [...m.querySelectorAll('a[href]')].map(a => {
    let blk = a.closest('td,li,div,tr') || a.parentElement;
    return {t: (a.innerText || '').trim().slice(0, 200), h: a.href, b: ((blk && blk.innerText) || '').trim().slice(0, 400)};
  });
  return JSON.stringify({subject: subj, text: m.innerText, anchors: anchors});
})()"""


def _job(company, title, location, url, posted, source, remote=None):
    uid = re.sub(r"[?#].*$", "", url or "") or f"{company}|{title}"
    return {"company": (company or "").strip(), "title": (title or "").strip(), "location": (location or "").strip(),
            "remote": remote, "url": url or "", "apply_url": url or "", "posted": posted, "description_text": "",
            "ats": f"alert:{source}", "id": uid[-80:]}


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip(" -|·\u00b7")


def parse_indeed(msg, posted=None):
    """Indeed: subject '<title> na empresa <company>' (recommendation) and digest blocks 'title / company / location'."""
    jobs = []
    subj = msg.get("subject", "")
    m = re.search(r"(?:vaga\s+(?:de|para)\s+)?(.+?)\s+na empresa\s+(.+?)(?:\s*[-|:]\s*.*)?$", subj, re.I)
    first_link = next((a["h"] for a in msg.get("anchors", []) if re.search(r"indeed\.com/(rc/clk|viewjob|pagead|m/)|/cmp/|jk=", a["h"])), "")
    if m:
        jobs.append(_job(m.group(2), m.group(1), "", first_link, posted, "indeed"))
    for a in msg.get("anchors", []):
        if not re.search(r"indeed\.com/(rc/clk|viewjob|pagead)|jk=", a["h"]):
            continue
        lines = [l.strip() for l in a.get("b", "").splitlines() if l.strip()]
        if len(lines) >= 2 and a["t"] and a["t"] in lines[0:2]:
            title = a["t"]
            rest = [l for l in lines if l != title]
            company = rest[0] if rest else ""
            loc = rest[1] if len(rest) > 1 else ""
            if re.search(r"(?i)^(ver|view|candidat|apply|salvar|save)", title):
                continue
            jobs.append(_job(company, title, loc, a["h"], posted, "indeed", remote=bool(re.search(r"(?i)remot|home", loc))))
    return _dedupe(jobs)


def parse_linkedin(msg, posted=None):
    """LinkedIn job alert: anchors to /comm/jobs/view/<id>; block = title / company / location."""
    jobs = []
    for a in msg.get("anchors", []):
        mm = re.search(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)", a["h"])
        if not mm:
            continue
        lines = [l.strip() for l in a.get("b", "").splitlines() if l.strip()]
        title = a["t"] or (lines[0] if lines else "")
        if not title or re.search(r"(?i)^(ver vaga|view job|candidat|apply|see all)", title):
            continue
        rest = [l for l in lines if l != title and not re.search(r"(?i)candidatura simplificada|easy apply|\bh[aá] \d|ago|ver vaga", l)]
        company, loc = "", ""
        if rest:
            first = rest[0]
            if "·" in first:
                company, loc = [x.strip() for x in first.split("·", 1)]
            else:
                company = first
                loc = rest[1] if len(rest) > 1 else ""
        url = f"https://www.linkedin.com/jobs/view/{mm.group(1)}/"
        jobs.append(_job(company, title, loc, url, posted, "linkedin", remote=bool(re.search(r"(?i)remot", loc))))
        jobs[-1]["id"] = mm.group(1)
    return _dedupe(jobs)


def parse_gupy(msg, posted=None):
    """Gupy alerts: anchors to *.gupy.io/job/... or /jobs/<id>; block = title / company / location."""
    jobs = []
    for a in msg.get("anchors", []):
        if not re.search(r"gupy\.io/(job|jobs)/", a["h"]):
            continue
        lines = [l.strip() for l in a.get("b", "").splitlines() if l.strip()]
        title = a["t"] or (lines[0] if lines else "")
        if not title or re.search(r"(?i)^(ver|candidat|saiba|apply)", title):
            continue
        rest = [l for l in lines if l != title]
        sub = re.search(r"https?://([a-z0-9-]+)\.gupy\.io", a["h"])
        company = rest[0] if rest else (sub.group(1) if sub else "")
        loc = rest[1] if len(rest) > 1 else ""
        jobs.append(_job(company, title, loc, a["h"], posted, "gupy", remote=bool(re.search(r"(?i)remot", loc))))
    return _dedupe(jobs)


def parse_infojobs(msg, posted=None):
    jobs = []
    for a in msg.get("anchors", []):
        if not re.search(r"infojobs\.com\.br/(vaga|Detail)|pandape\.infojobs", a["h"], re.I):
            continue
        lines = [l.strip() for l in a.get("b", "").splitlines() if l.strip()]
        title = a["t"] or (lines[0] if lines else "")
        if not title or re.search(r"(?i)^(ver|candidat|saiba|apply|inscrever)", title):
            continue
        rest = [l for l in lines if l != title]
        company = rest[0] if rest else ""
        loc = rest[1] if len(rest) > 1 else ""
        jobs.append(_job(company, title, loc, a["h"], posted, "infojobs", remote=bool(re.search(r"(?i)remot|home", loc))))
    return _dedupe(jobs)


PARSERS = {"indeed": parse_indeed, "linkedin": parse_linkedin, "gupy": parse_gupy, "infojobs": parse_infojobs}


def _dedupe(jobs):
    seen, out = set(), []
    for j in jobs:
        k = (j["title"].lower(), j["company"].lower())
        if k in seen or not j["title"]:
            continue
        seen.add(k)
        out.append(j)
    return out


async def _read_all(days, max_msgs):
    sys.path.insert(0, PIPELINE)
    import ffmail  # noqa: E402  (open_session, BASE, ME)
    ws, b = await ffmail.open_session()
    ctx, results = None, []
    try:
        ctx = (await b.call("browsingContext.create", type="tab", background=True))["context"]

        async def ev(expr):
            r = await b.call("script.evaluate", expression=expr, target={"context": ctx}, awaitPromise=True,
                             resultOwnership="none")
            return None if r.get("type") == "exception" else ffmail._val(r["result"])

        await b.call("browsingContext.navigate", context=ctx, url=ffmail.BASE + "#inbox", wait="complete")
        ok = False
        for _ in range(20):
            await asyncio.sleep(1.5)
            href, title = await ev("location.href"), (await ev("document.title") or "")
            if href and "accounts.google.com" in href:
                raise RuntimeError("Gmail not signed in in Firefox")
            if ffmail.ME in title.lower():
                ok = True
                break
        if not ok:
            raise RuntimeError(f"signed-in Gmail address is not {ffmail.ME}; refusing to read")
        after = int(time.time()) - days * 86400
        for source, sender in SENDERS.items():
            q = f"from:({sender}) after:{after}"
            url = ffmail.BASE + "#search/" + urllib.parse.quote(q)
            await b.call("browsingContext.navigate", context=ctx, url=url, wait="complete")
            await asyncio.sleep(3)
            n = await ev("document.querySelectorAll('div[role=main] tr.zA').length") or 0
            for i in range(min(int(n), max_msgs)):
                if i:
                    await b.call("browsingContext.navigate", context=ctx, url=url, wait="complete")
                    await asyncio.sleep(3)
                xy = await ev(f"(() => {{ const r = document.querySelectorAll('div[role=main] tr.zA')[{i}]; if (!r) return null;"
                              f" const b = r.getBoundingClientRect(); return [b.x + b.width * 0.5, b.y + b.height / 2]; }})()")
                if not xy:
                    break
                await b.call("input.performActions", context=ctx, actions=[{"type": "pointer", "id": "m", "actions": [
                    {"type": "pointerMove", "x": int(xy[0]), "y": int(xy[1])}, {"type": "pointerDown", "button": 0},
                    {"type": "pointerUp", "button": 0}]}])
                body = ""
                for _ in range(8):
                    await asyncio.sleep(1.5)
                    body = await ev(BODY_JS) or ""
                    if body:
                        break
                if body:
                    try:
                        results.append((source, json.loads(body)))
                    except ValueError:
                        pass
    finally:
        try:
            if ctx:
                await b.call("browsingContext.close", context=ctx)
            await b.call("session.end")
        except Exception:
            pass
        await ws.close()
    return results


def fetch_alert_jobs(days=3, max_msgs=25):
    """Returns normalized jobs parsed from alert e-mails. Raises if Firefox/Gmail is unavailable (poll.py logs it)."""
    msgs = asyncio.run(_read_all(days, max_msgs))
    today = time.strftime("%Y-%m-%d")
    jobs = []
    for source, msg in msgs:
        jobs.extend(PARSERS[source](msg, posted=today))
    return jobs


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--max", type=int, default=25)
    a = ap.parse_args()
    for j in fetch_alert_jobs(a.days, a.max):
        print(json.dumps(j, ensure_ascii=False))
