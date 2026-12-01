#!/usr/bin/env python3
"""Job-feed poller: reads public ATS job feeds directly, filters hard, dedupes, writes candidates.

Zero LLM, no logins, no applying, no e-mail. Run with PYTHONUTF8=1.
  python poll.py run [--days 7] [--only gupy,greenhouse] [--company NAME] [--alerts] [--no-save]
  python poll.py verify [--only ...] [--company ...]
  python poll.py stats
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import difflib
import html
import json
import random
import re
import sys
import threading
import time
import unicodedata
import urllib.parse
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
UA = "JobFeedPoller/1.0 (personal job-search tool; reads public job feeds; polite rate limit)"
APPLIED_TXT = HERE.parent / "data" / "applied_index.txt"
APPLICATIONS_MD = HERE.parent / "data" / "APPLICATIONS.md"
LOG = []


def log(msg):
    LOG.append(msg)
    print(msg, file=sys.stderr)


# --------------------------------------------------------------------------- text helpers
def strip_html(s):
    if not s:
        return ""
    s = html.unescape(html.unescape(str(s)))  # greenhouse double-escapes
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>|</h\d>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v\xa0]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).strip()


def sq(s):
    return re.sub(r"\s+", " ", norm(s)).strip()


def make_job(company, title, location="", remote=None, url="", apply_url="", posted=None,
             description_text="", ats="", id=""):
    return {"company": company or "", "title": (title or "").strip(), "location": (location or "").strip(),
            "remote": remote, "url": url or "", "apply_url": apply_url or url or "",
            "posted": posted, "description_text": description_text or "", "ats": ats, "id": str(id)}


def iso_date(v):
    """Return YYYY-MM-DD from ISO strings / epoch ms / None."""
    if v in (None, "", 0):
        return None
    if isinstance(v, (int, float)):
        v = v / 1000 if v > 1e11 else v
        return dt.datetime.fromtimestamp(v, dt.timezone.utc).strftime("%Y-%m-%d")
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(v))
    return m.group(1) if m else None


def workday_posted(s, today=None):
    today = today or dt.date.today()
    s = (s or "").lower()
    if "today" in s:
        return today.isoformat()
    if "yesterday" in s:
        return (today - dt.timedelta(days=1)).isoformat()
    m = re.search(r"(\d+)\+?\s*days?", s)
    if m:
        return (today - dt.timedelta(days=int(m.group(1)))).isoformat()
    return None


def looks_remote(*texts):
    return bool(re.search(r"remote|remoto|home ?office|anywhere|worldwide|teletrabalho|work from home|trabalho a dist",
                          " ".join(t or "" for t in texts), re.I))


# --------------------------------------------------------------------------- polite HTTP
class Robots:
    """Minimal robots.txt matcher (supports * and $, longest match wins, Allow beats Disallow on tie)."""

    def __init__(self, text):
        self.rules = []  # (is_allow, regex, length)
        groups, cur, last_ua = {}, [], False
        for raw in (text or "").splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            k, v = [x.strip() for x in line.split(":", 1)]
            k = k.lower()
            if k == "user-agent":
                if not last_ua:
                    cur = []
                cur.append(v.lower())
                last_ua = True
                for u in cur:
                    groups.setdefault(u, [])
            else:
                last_ua = False
                if k in ("allow", "disallow"):
                    for u in cur:
                        groups[u].append((k == "allow", v))
        mine = groups.get("jobfeedpoller") or groups.get("*") or []
        for allow, pat in mine:
            if not pat:
                continue
            rx = re.escape(pat).replace(r"\*", ".*")
            if rx.endswith(r"\$"):
                rx = rx[:-2] + "$"
            self.rules.append((allow, re.compile(rx), len(pat)))

    def ok(self, path):
        best = None
        for allow, rx, ln in self.rules:
            if rx.match(path):
                if best is None or ln > best[1] or (ln == best[1] and allow):
                    best = (allow, ln)
        return True if best is None else best[0]


class Http:
    def __init__(self, delay=(1.0, 2.0), timeout=25):
        self.delay, self.timeout = delay, timeout
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        from http.cookiejar import DefaultCookiePolicy
        self.s.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))  # stateless: no cookies kept
        self.locks, self.last, self.robots = {}, {}, {}
        self.g = threading.Lock()
        self.stats = {"requests": 0, "errors": 0, "blocked": 0}

    def _host_lock(self, host):
        with self.g:
            return self.locks.setdefault(host, threading.Lock())

    def _wait(self, host):
        gap = random.uniform(*self.delay)
        w = self.last.get(host, 0) + gap - time.time()
        if w > 0:
            time.sleep(w)
        self.last[host] = time.time()

    def allowed(self, url):
        u = urllib.parse.urlsplit(url)
        origin = f"{u.scheme}://{u.netloc}"
        if origin not in self.robots:
            lock = self._host_lock(u.netloc)
            with lock:
                self._wait(u.netloc)
                try:
                    r = self.s.get(origin + "/robots.txt", timeout=self.timeout)
                    self.robots[origin] = Robots(r.text) if r.status_code == 200 else Robots("")
                except Exception as e:
                    log(f"robots fetch failed {origin}: {e}")
                    self.robots[origin] = Robots("")
        path = u.path + (("?" + u.query) if u.query else "")
        return self.robots[origin].ok(path or "/")

    def request(self, method, url, **kw):
        """Returns requests.Response or None (never raises)."""
        host = urllib.parse.urlsplit(url).netloc
        if not self.allowed(url):
            self.stats["blocked"] += 1
            log(f"robots.txt disallows {url}")
            return None
        for attempt in (1, 2):
            with self._host_lock(host):
                self._wait(host)
                try:
                    self.stats["requests"] += 1
                    r = self.s.request(method, url, timeout=self.timeout, **kw)
                except Exception as e:
                    self.stats["errors"] += 1
                    log(f"{method} {url} failed: {type(e).__name__}: {e}")
                    r = None
            if r is not None and r.status_code == 429 and attempt == 1:
                time.sleep(5)
                continue
            return r
        return None

    def get_json(self, url, **kw):
        r = self.request("GET", url, **kw)
        if r is None or r.status_code != 200:
            if r is not None:
                log(f"GET {url} -> HTTP {r.status_code}")
            return None
        try:
            return r.json()
        except Exception:
            log(f"GET {url} -> not JSON")
            return None

    def post_json(self, url, body, **kw):
        r = self.request("POST", url, json=body, **kw)
        if r is None or r.status_code != 200:
            if r is not None:
                log(f"POST {url} -> HTTP {r.status_code}")
            return None
        try:
            return r.json()
        except Exception:
            return None

    def get_text(self, url, **kw):
        r = self.request("GET", url, **kw)
        if r is None or r.status_code != 200:
            if r is not None:
                log(f"GET {url} -> HTTP {r.status_code}")
            return None
        r.encoding = r.encoding or "utf-8"
        return r.text


class Res(list):
    listed = 0


def next_data(page_html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page_html or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


# --------------------------------------------------------------------------- fetchers (one per ATS)
# Each: fetch_x(co, http, want=None) -> Res of normalized dicts.
# want(partial_job)->bool lets list-then-detail ATSs skip detail requests for obvious non-matches.
def _want(want, j):
    return True if want is None else bool(want(j))


def norm_greenhouse(co, j):
    loc = (j.get("location") or {}).get("name", "")
    offices = ", ".join(o.get("name", "") for o in j.get("offices") or [] if o.get("name"))
    if offices and offices not in loc:
        loc = f"{loc} | {offices}" if loc else offices
    return make_job(co["name"], j.get("title"), loc, looks_remote(loc, j.get("title")), j.get("absolute_url"),
                    j.get("absolute_url"), iso_date(j.get("first_published") or j.get("updated_at")),
                    strip_html(j.get("content")), "greenhouse", j.get("id"))


def fetch_greenhouse(co, http, want=None):
    d = http.get_json(f"https://boards-api.greenhouse.io/v1/boards/{co['slug']}/jobs?content=true")
    out = Res()
    if not d:
        return out
    out.listed = len(d.get("jobs", []))
    out.extend(norm_greenhouse(co, j) for j in d.get("jobs", []))
    return out


def norm_lever(co, j):
    cat = j.get("categories") or {}
    loc = ", ".join([x for x in [cat.get("location")] + list(cat.get("allLocations") or []) if x])
    loc = ", ".join(dict.fromkeys(loc.split(", ")))
    wt = (j.get("workplaceType") or "").lower()
    remote = True if wt == "remote" else (False if wt in ("on-site", "hybrid") else looks_remote(loc))
    desc = j.get("descriptionPlain") or strip_html(j.get("description"))
    for l in j.get("lists") or []:
        desc += "\n" + (l.get("text") or "") + "\n" + strip_html(l.get("content"))
    desc += "\n" + (j.get("additionalPlain") or "")
    return make_job(co["name"], j.get("text"), loc, remote, j.get("hostedUrl"), j.get("applyUrl"),
                    iso_date(j.get("createdAt")), desc.strip(), "lever", j.get("id"))


def fetch_lever(co, http, want=None):
    d = http.get_json(f"https://api.lever.co/v0/postings/{co['slug']}?mode=json")
    out = Res()
    if not isinstance(d, list):
        return out
    out.listed = len(d)
    out.extend(norm_lever(co, j) for j in d)
    return out


def norm_ashby(co, j):
    loc = j.get("location") or ""
    sec = [s if isinstance(s, str) else (s.get("location") or "") for s in j.get("secondaryLocations") or []]
    loc = ", ".join([x for x in [loc] + sec if x])
    remote = True if j.get("isRemote") else (False if j.get("workplaceType") in ("OnSite", "Hybrid") else looks_remote(loc))
    return make_job(co["name"], j.get("title"), loc, remote, j.get("jobUrl"), j.get("applyUrl") or j.get("jobUrl"),
                    iso_date(j.get("publishedAt")), j.get("descriptionPlain") or strip_html(j.get("descriptionHtml")),
                    "ashby", j.get("id"))


def fetch_ashby(co, http, want=None):
    d = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(co['slug'])}")
    out = Res()
    if not d:
        return out
    out.listed = len(d.get("jobs", []))
    out.extend(norm_ashby(co, j) for j in d.get("jobs", []) if j.get("isListed", True))
    return out


def norm_workable(co, j):
    locs = j.get("locations") or []
    loc = ", ".join(dict.fromkeys(", ".join(x for x in [l.get("city"), l.get("region"), l.get("country")] if x)
                                  for l in locs)) or ", ".join(x for x in [j.get("city"), j.get("state"), j.get("country")] if x)
    remote = bool(j.get("telecommuting")) or looks_remote(j.get("title"))
    return make_job(co["name"], j.get("title"), loc, remote, j.get("url") or j.get("shortlink"),
                    j.get("application_url") or j.get("url"), iso_date(j.get("published_on") or j.get("created_at")),
                    strip_html(j.get("description")), "workable", j.get("shortcode"))


def fetch_workable(co, http, want=None):
    d = http.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{co['slug']}?details=true")
    out = Res()
    if not d:
        return out
    out.listed = len(d.get("jobs", []))
    out.extend(norm_workable(co, j) for j in d.get("jobs", []))
    return out


def norm_sr_list(co, j):
    loc = j.get("location") or {}
    ltxt = loc.get("fullLocation") or ", ".join(x for x in [loc.get("city"), loc.get("region"), loc.get("country")] if x)
    remote = True if loc.get("remote") else (False if loc.get("hybrid") else looks_remote(ltxt))
    pid = j.get("id")
    return make_job(co["name"], j.get("name"), ltxt, remote, f"https://jobs.smartrecruiters.com/{co['slug']}/{pid}",
                    f"https://jobs.smartrecruiters.com/{co['slug']}/{pid}", iso_date(j.get("releasedDate")), "",
                    "smartrecruiters", pid)


def fetch_smartrecruiters(co, http, want=None):
    out, offset, listed = Res(), 0, 0
    while offset < 300:
        d = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{co['slug']}/postings?limit=100&offset={offset}")
        if not d or not d.get("content"):
            break
        listed += len(d["content"])
        for j in d["content"]:
            job = norm_sr_list(co, j)
            if not _want(want, job):
                continue
            det = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{co['slug']}/postings/{j['id']}")
            if det:
                sec = (det.get("jobAd") or {}).get("sections") or {}
                job["description_text"] = strip_html(" ".join((sec.get(k) or {}).get("text", "") for k in
                                                              ("companyDescription", "jobDescription", "qualifications", "additionalInformation")))
                job["url"] = det.get("postingUrl") or job["url"]
                job["apply_url"] = det.get("applyUrl") or job["url"]
            out.append(job)
        offset += 100
        if offset >= d.get("totalFound", 0):
            break
    out.listed = listed
    return out


def fetch_workday(co, http, want=None):
    """co: tenant, wd (e.g. 'wd5'), site; optional search (list of searchText)."""
    base = f"https://{co['tenant']}.{co.get('wd', 'wd1')}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{co['tenant']}/{co['site']}"
    seen, out, listed = {}, Res(), 0
    for term in co.get("search") or ["Brazil", "Rio de Janeiro"]:
        offset = 0
        while offset < 100:
            d = http.post_json(f"{api}/jobs", {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": term})
            if not d or not d.get("jobPostings"):
                break
            for p in d["jobPostings"]:
                seen.setdefault(p["externalPath"], p)
            offset += 20
            if offset >= d.get("total", 0):
                break
    listed = len(seen)
    for path, p in seen.items():
        loc = p.get("locationsText") or ""
        job = make_job(co["name"], p.get("title"), loc, looks_remote(loc, p.get("title")),
                       f"{base}/{co['site']}{path}", f"{base}/{co['site']}{path}", workday_posted(p.get("postedOn")),
                       "", "workday", (p.get("bulletFields") or [path])[0])
        if not _want(want, job):
            continue
        det = http.get_json(f"{api}{path}")
        if det and det.get("jobPostingInfo"):
            i = det["jobPostingInfo"]
            job["description_text"] = strip_html(i.get("jobDescription"))
            job["posted"] = iso_date(i.get("startDate")) or job["posted"]
            if i.get("location"):
                locs = [i["location"]] + [x for x in (i.get("additionalLocations") or [])]
                job["location"] = " | ".join(dict.fromkeys(locs))
            job["remote"] = looks_remote(job["location"], i.get("remoteType"), job["title"])
            job["url"] = i.get("externalUrl") or job["url"]
            job["apply_url"] = job["url"]
        out.append(job)
    out.listed = listed
    return out


def _gupy_loc(city, state, wt):
    parts = [x for x in [city, state] if x]
    return ", ".join(parts) or "", wt


def gupy_job_from_portal(p):
    wt = p.get("workplaceType") or ""
    loc = ", ".join(x for x in [p.get("city"), p.get("state")] if x)
    return make_job(p.get("careerPageName"), p.get("name"), loc, wt == "remote", p.get("jobUrl"), p.get("jobUrl"),
                    iso_date(p.get("publishedDate")), strip_html(p.get("description")), "gupy", p.get("id"))


def fetch_gupy(co, http, want=None):
    """Company career page https://<slug>.gupy.io/ (SSR __NEXT_DATA__), job pages for details."""
    sub = co["slug"]
    page = http.get_text(f"https://{sub}.gupy.io/")
    out = Res()
    nd = next_data(page)
    if not nd:
        return out
    pp = nd["props"]["pageProps"]
    jobs = pp.get("jobs") or []
    out.listed = len(jobs)
    cname = (pp.get("careerPage") or {}).get("name") or co["name"]
    for j in jobs:
        a = (j.get("workplace") or {}).get("address") or {}
        wt = (j.get("workplace") or {}).get("workplaceType") or ""
        loc = ", ".join(x for x in [a.get("city"), a.get("state")] if x)
        job = make_job(co["name"], j.get("title"), loc, wt == "remote", f"https://{sub}.gupy.io/jobs/{j['id']}",
                       f"https://{sub}.gupy.io/jobs/{j['id']}", None, "", "gupy", j["id"])
        if not _want(want, job):
            continue
        det = next_data(http.get_text(job["url"]) or "")
        dj = ((det or {}).get("props") or {}).get("pageProps", {}).get("job")
        if dj:
            job["posted"] = iso_date(dj.get("publishedAt"))
            job["description_text"] = strip_html(" ".join(str(dj.get(k) or "") for k in
                                                          ("description", "responsibilities", "prerequisites", "relevantExperiences")))
            job["remote"] = dj.get("workplaceType") == "remote"
            job["location"] = ", ".join(x for x in [dj.get("addressCity"), dj.get("addressStateShortName")] if x) or job["location"]
        out.append(job)
    return out


def fetch_gupy_portal(co, http, want=None):
    """portal.gupy.io job-search SSR (initialJobList). co: terms[], states[] (optional), pages."""
    out, seen = Res(), set()
    states = co.get("states") or ["Rio de Janeiro", ""]
    for term in co.get("terms") or []:
        for st in states:
            for pg in range(1, int(co.get("pages", 2)) + 1):
                q = {"term": term}
                if st:
                    q["state"] = st
                else:
                    q["workplaceType"] = "remote"
                if pg > 1:
                    q["page"] = pg
                url = "https://portal.gupy.io/job-search/" + "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in q.items())
                nd = next_data(http.get_text(url))
                il = (((nd or {}).get("props") or {}).get("pageProps") or {}).get("initialJobList") or {}
                data = il.get("data") or []
                for p in data:
                    if p["id"] in seen:
                        continue
                    seen.add(p["id"])
                    out.append(gupy_job_from_portal(p))
                tot = (il.get("pagination") or {}).get("total", 0)
                if pg * 12 >= tot or not data:
                    break
    out.listed = len(out)
    return out


def fetch_inhire(co, http, want=None):
    hdr = {"x-tenant": co["slug"]}
    d = http.get_json("https://api.inhire.app/job-posts/public/pages", headers=hdr)
    out = Res()
    if not d:
        return out
    jp = d.get("jobsPage") or []
    out.listed = len(jp)
    tn = d.get("tenantName") or co["name"]
    for j in jp:
        if j.get("status", "published") != "published":
            continue
        wt = (j.get("workplaceType") or "").lower()
        loc = j.get("location") or ""
        url = f"https://{co['slug']}.inhire.app/vagas/{j['jobId']}"
        job = make_job(co["name"] or tn, (j.get("displayName") or "").strip(), loc, wt == "remote", url, url, None, "",
                       "inhire", j["jobId"])
        if not _want(want, job):
            continue
        det = http.get_json(f"https://api.inhire.app/job-posts/public/pages/{j['jobId']}", headers=hdr)
        if det:
            job["posted"] = iso_date(det.get("publishedAt") or det.get("createdAt"))
            job["description_text"] = strip_html(det.get("description"))
            job["location"] = det.get("location") or loc
            bits = (det.get("jobBoardsData") or {}).get("indeedATSIntegration") or {}
            job["url"] = bits.get("jobUrl") or url
            job["apply_url"] = job["url"]
        out.append(job)
    return out


def fetch_breezy(co, http, want=None):
    d = http.get_json(f"https://{co['slug']}.breezy.hr/json")
    out = Res()
    if not isinstance(d, list):
        return out
    out.listed = len(d)
    for j in d:
        loc = j.get("location") or {}
        ltxt = loc.get("name") or ""
        rem = bool(loc.get("is_remote")) or looks_remote(ltxt)
        out.append(make_job(co["name"], j.get("name"), ltxt, rem, j.get("url"), j.get("url"),
                            iso_date(j.get("published_date")), strip_html(j.get("description")), "breezy", j.get("id")))
    return out


def fetch_pandape(co, http, want=None):
    """Pandape/InfoJobs tenant: best-effort HTML parse of the vacancy list."""
    base = f"https://{co['slug']}.pandape.infojobs.com.br"
    page = http.get_text(base + "/")
    out = Res()
    if not page:
        return out
    seen = set()
    for m in re.finditer(r'<a[^>]+href="(/Detail/(\d+))"[^>]*>(.*?)</a>', page, re.S):
        if m.group(2) in seen:
            continue
        seen.add(m.group(2))
        title = strip_html(m.group(3)).split("\n")[0]
        if not title:
            continue
        job = make_job(co["name"], title, "", None, base + m.group(1), base + m.group(1), None, "", "pandape", m.group(2))
        out.append(job)
    out.listed = len(out)
    return out


def fetch_datarow(co, http, want=None):
    r"""Jobs2Web / SuccessFactors-style career sites that render <tr class="data-row"> in SSR HTML (e.g. careers.wella.com).
    co: base (https://host), search (list of locationsearch values, default ["Brazil"])."""
    base = co["base"].rstrip("/")
    out, seen = Res(), set()
    for loc in co.get("search") or ["Brazil"]:
        page = http.get_text(f"{base}/search/?q=&locationsearch={urllib.parse.quote(loc)}")
        for row in re.findall(r'<tr class="data-row".*?</tr>', page or "", re.S):
            m = re.search(r'<a[^>]+href="([^"]+)"[^>]*class="jobTitle-link"[^>]*>(.*?)</a>', row, re.S) or                 re.search(r'<a[^>]+class="jobTitle-link"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', row, re.S)
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            lm = re.search(r'colLocation.*?<span class="jobLocation">\s*(.*?)\s*</span>', row, re.S)
            url = urllib.parse.urljoin(base + "/", html.unescape(m.group(1)))
            jid = re.search(r"/(\d{5,})/?$", m.group(1))
            job = make_job(co["name"], strip_html(m.group(2)), strip_html(lm.group(1)) if lm else "", None, url, url, None, "",
                           "datarow", jid.group(1) if jid else url)
            out.append(job)
    out.listed = len(out)
    kept = Res()
    for job in out:
        if not _want(want, job) and want is not None:
            continue
        page = http.get_text(job["url"])
        if page:
            d = re.search(r'itemprop="datePosted" content="[A-Za-z]{3} ([A-Za-z]{3}) (\d{1,2}) [\d:]+ \w+ (\d{4})"', page)
            if d:
                try:
                    job["posted"] = dt.datetime.strptime(f"{d.group(1)} {d.group(2)} {d.group(3)}", "%b %d %Y").strftime("%Y-%m-%d")
                except ValueError:
                    pass
            body = re.search(r'itemprop="description"[^>]*>(.*?)</span>\s*</div>', page, re.S)
            job["description_text"] = strip_html(body.group(1) if body else "")[:6000]
        kept.append(job)
    kept.listed = out.listed
    return kept


def fetch_himalayas(co, http, want=None):
    """Aggregator: search API, page 1 per term only (robots.txt disallows the page= parameter). co: terms[]."""
    out, seen = Res(), set()
    for term in co.get("terms") or ["procurement"]:
        d = http.get_json("https://himalayas.app/jobs/api/search?" + urllib.parse.urlencode({"q": term, "country": "Brazil"}))
        for j in (d or {}).get("jobs", []):
            key = j.get("guid") or j.get("applicationLink") or (j.get("companyName"), j.get("title"))
            if key in seen:
                continue
            seen.add(key)
            lr = j.get("locationRestrictions") or []
            loc = "Remote (" + (", ".join(lr) if lr else "Worldwide") + ")"
            url = j.get("applicationLink") or j.get("guid") or ""
            out.append(make_job(j.get("companyName"), j.get("title"), loc, True, j.get("guid") or url, url,
                                iso_date(j.get("pubDate")), strip_html(j.get("description") or j.get("excerpt")),
                                "himalayas", j.get("guid") or url))
    out.listed = len(out)
    return out


def fetch_jobicy(co, http, want=None):
    out, seen = Res(), set()
    for geo in co.get("geos") or ["latam", "brazil"]:
        d = http.get_json(f"https://jobicy.com/api/v2/remote-jobs?count=50&geo={geo}")
        for j in (d or {}).get("jobs", []):
            if j["id"] in seen:
                continue
            seen.add(j["id"])
            geo_t = j.get("jobGeo") or ""
            out.append(make_job(j.get("companyName"), j.get("jobTitle"), f"Remote ({geo_t})", True, j.get("url"),
                                j.get("url"), iso_date(j.get("pubDate")),
                                strip_html(j.get("jobDescription") or j.get("jobExcerpt")), "jobicy", j["id"]))
    out.listed = len(out)
    return out


# empregos.com.br (learned 2026-11-22). Server-rendered search pages, no API. robots.txt allows /vagas/ and /vaga/
# (disallows /buscar-vagas, /curriculos/, /redir.aspx). URL forms that work with curl:
#   https://www.empregos.com.br/vagas/<term-slug>                       national, 20 cards
#   https://www.empregos.com.br/vagas/<term-slug>-em-rio-de-janeiro-rj  city-scoped, ~20 cards (best for Rio)
# Pagination (/vagas/<x>/2, ?pagina=2, ?p=2) returns the same page 1 or nothing to curl, so use many specific terms
# instead of pages. Terms match loosely (e.g. "desenvolvedor-de-ia" returns plain "Desenvolvedor"): filter by title.
# Card: id="job-card"; aria-label "Abrir detalhes da vaga <title>"; company = img alt "Logo da empresa <name>"; location
# "<City>, <UF>"; mode Presencial|Remoto|Híbrido; salary "R$ 9.000,00" or "À combinar"; "Publicada há N dias".
# The card excerpt is often boilerplate ("Atuará nas atividades internas..."); the real text is on /vaga/<id>/<slug>
# between "Descrição da vaga" and "Sobre a empresa". Apply/login/profile notes: pipeline/adapters/empregos.py.
EMP_BASE = "https://www.empregos.com.br"


def _emp_text(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h or ""))).strip()


def _emp_posted(s, today=None):
    today = today or dt.date.today()
    s = (s or "").lower()
    if "hoje" in s or "hora" in s or "minuto" in s:
        return today.isoformat()
    m = re.search(r"(\d+)\s*dia", s)
    if m:
        return (today - dt.timedelta(days=int(m.group(1)))).isoformat()
    m = re.search(r"(\d+)\s*m[eê]s", s)
    return (today - dt.timedelta(days=30 * int(m.group(1)))).isoformat() if m else None


def empregos_cards(page_html, today=None):
    """Parse one empregos.com.br search page -> list of dicts (id, url, title, company, location, mode, salary,
    posted, excerpt). Pure; tested against fixtures/empregos_search.html."""
    out, seen = [], set()
    for c in (page_html or "").split('id="job-card"')[1:]:
        m = re.search(r'href="(/vaga/(\d+)/[^"]+)"', c)
        if not m or m.group(2) in seen:
            continue
        seen.add(m.group(2))
        title = re.search(r'aria-label="Abrir detalhes da vaga ([^"]*)"', c)
        comp = (re.search(r'alt="Logo da empresa ([^"]*)"', c) or re.search(r'href="[^"]*/empresa/[^"]*"[^>]*>(.*?)</a>', c, re.S)
                or re.search(r'<h3 class="[^"]*text-ciano100[^"]*"[^>]*>(.*?)</h3>', c, re.S))
        bits = [_emp_text(x) for x in re.findall(r">([^<>]{2,300})<", c)]
        loc = next((b for b in bits if re.fullmatch(r"[^,]{2,60}, [A-Z]{2}", b)), "")
        mode = next((b for b in bits if b in ("Presencial", "Remoto", "Híbrido", "Home Office")), "")
        sal = next((b for b in bits if b.startswith("R$") or b == "À combinar"), "")
        pub = next((b for b in bits if b.startswith("Publicada")), "")
        exc = re.search(r'line-clamp-5[^"]*">(.*?)</div>', c, re.S)
        out.append({"id": m.group(2), "url": EMP_BASE + m.group(1), "title": html.unescape(title.group(1)).strip() if title else "",
                    "company": _emp_text(comp.group(1)) if comp else "", "location": loc, "mode": mode, "salary": sal,
                    "posted": _emp_posted(pub, today), "excerpt": _emp_text(exc.group(1)) if exc else ""})
    return out


def empregos_detail(page_html):
    """Job page -> description text (between 'Descrição da vaga' and 'Sobre a empresa'), salary, mode."""
    t = _emp_text(re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", page_html or ""))
    a, b = t.find("Descrição da vaga"), t.find("Sobre a empresa")
    desc = t[a + len("Descrição da vaga"):b if b > a else None].strip() if a >= 0 else ""
    desc = re.sub(r"\s*(Tem interesse\?|Compartilhar pelo WhatsApp).*$", "", desc)
    sal = re.search(r"Remuneração\s+(R\$ ?[\d.,]+)", t)
    mode = re.search(r"Tipo de vaga\s+(Presencial|Remoto|Híbrido)", t)
    return {"description": desc, "salary": sal.group(1) if sal else "", "mode": mode.group(1) if mode else ""}


def fetch_empregos(co, http, want=None):
    """empregos.com.br search. co: terms[] (slugs), scopes[]: "br" = national, "<cidade>-<uf>" (e.g. "belo-horizonte-mg")
    = -em-<cidade>-<uf>; "rio" is kept as a short form of "rio-de-janeiro-rj".
    Job pages are fetched only for cards that pass `want` (the real description lives there)."""
    out, seen = Res(), set()
    for term in co.get("terms") or ["comprador"]:
        for scope in co.get("scopes") or ["rio", "br"]:
            city = "rio-de-janeiro-rj" if scope == "rio" else scope
            url = f"{EMP_BASE}/vagas/{term}" + ("" if scope == "br" else f"-em-{city}")
            for c in empregos_cards(http.get_text(url) or ""):
                if c["id"] in seen:
                    continue
                seen.add(c["id"])
                out.listed += 1
                remote = c["mode"] in ("Remoto", "Home Office")
                loc = c["location"] + (" (remoto)" if remote else " (híbrido)" if c["mode"] == "Híbrido" else "")
                job = make_job(c["company"], c["title"], loc, remote, c["url"], c["url"], c["posted"],
                               c["excerpt"] + (f" Salário: {c['salary']}." if c["salary"] else ""), "empregos", c["id"])
                if not _want(want, job):
                    continue
                det = empregos_detail(http.get_text(c["url"]) or "")
                if det["description"]:
                    job["description_text"] = det["description"] + (f" Salário: {det['salary'] or c['salary']}." if (det["salary"] or c["salary"]) else "")
                out.append(job)
    return out


FETCHERS = {"greenhouse": fetch_greenhouse, "lever": fetch_lever, "ashby": fetch_ashby, "workable": fetch_workable,
            "smartrecruiters": fetch_smartrecruiters, "workday": fetch_workday, "gupy": fetch_gupy,
            "gupy_portal": fetch_gupy_portal, "inhire": fetch_inhire, "breezy": fetch_breezy,
            "pandape": fetch_pandape, "datarow": fetch_datarow, "himalayas": fetch_himalayas, "jobicy": fetch_jobicy,
            "empregos": fetch_empregos}


# --------------------------------------------------------------------------- filters
class Filters:
    def __init__(self, cfg):
        self.c = cfg
        fl = re.I | re.U
        self.tracks = {k: [re.compile(p, fl) for p in v] for k, v in cfg["tracks"].items()}
        self.ex_title = [re.compile(p, fl) for p in cfg["exclude_title"]]
        self.ex_desc = [re.compile(p, fl) for p in cfg["exclude_description"]]
        self.ex_company = [re.compile(p, fl) for p in cfg["exclude_company"]]
        self.us_only = [re.compile(p, fl) for p in cfg["us_only_description"]]
        self.rio = re.compile(cfg["rio_pattern"], fl)
        self.other_rj = re.compile(cfg["other_rj_cities"], fl)
        self.region_ok = re.compile(cfg["remote_region_ok"], fl)
        self.region_bad = re.compile(cfg["remote_region_bad"], fl)
        self.br_places = re.compile(cfg["brazil_places"], fl)
        self.remote_noise = re.compile(cfg["remote_noise"], fl)

    def track_of(self, title):
        for track, pats in self.tracks.items():
            for p in pats:
                m = p.search(title or "")
                if m:
                    return track, m.group(0)
        return None, None

    def location(self, job):
        """-> (ok, kind, note). kind in rio|remote|other."""
        loc = job.get("location") or ""
        remote = job.get("remote")
        txt = f"{loc} {job.get('title', '')}"
        is_rio = bool(self.rio.search(loc)) and not self.other_rj.search(loc)
        if is_rio and not (remote and re.search(r"\bremote|remoto", loc, re.I) and self.region_bad.search(loc)):
            return True, "rio", "Rio de Janeiro" + (" (remote)" if remote else "")
        if remote or looks_remote(loc):
            if self.region_ok.search(txt):
                return True, "remote", "remote, Brazil-eligible"
            if self.region_bad.search(loc):
                return False, "other", f"remote but region excludes Brazil: {loc}"
            left = self.remote_noise.sub(" ", loc)
            left = re.sub(r"[\W_]+", " ", left).strip()
            if not left:
                return True, "remote", "remote, region unspecified"
            if self.br_places.search(left):
                return True, "remote", "remote (Brazilian place)"
            return False, "other", f"remote but region unclear/non-Brazil: {loc}"
        return False, "other", f"on-site outside Rio: {loc or 'no location'}"

    def evaluate(self, job, days, today=None):
        """-> (ok, reason, track, keyword)"""
        today = today or dt.date.today()
        title = job.get("title", "")
        for rx in self.ex_company:
            if rx.search(job.get("company", "")) or rx.search(job.get("description_text", "")[:3000]):
                return False, "excluded company", None, None
        for rx in self.ex_title:
            if rx.search(title):
                return False, f"excluded title ({rx.pattern[:30]})", None, None
        track, kw = self.track_of(title)
        if not track:
            return False, "no track keyword", None, None
        ok, kind, note = self.location(job)
        if not ok:
            return False, note, track, kw
        job["_loc_kind"], job["_loc_note"] = kind, note
        p = job.get("posted")
        if p:
            try:
                age = (today - dt.date.fromisoformat(p)).days
            except ValueError:
                age = 0
            if age > days:
                return False, f"older than {days} days ({p})", track, kw
        desc = job.get("description_text", "")
        for rx in self.ex_desc:
            m = rx.search(desc)
            if m:
                return False, f"description excludes ({m.group(0)[:30]})", track, kw
        if kind == "remote":
            for rx in self.us_only:
                m = rx.search(desc)
                if m and not self.region_ok.search(job.get("location", "")):
                    return False, f"US/EU-only remote ({m.group(0)[:30]})", track, kw
        return True, note, track, kw

    def prefilter(self, job):
        """Cheap check on list-level data before fetching details."""
        if any(rx.search(job.get("title", "")) for rx in self.ex_title):
            return False
        if not self.track_of(job.get("title", ""))[0]:
            return False
        loc = job.get("location", "")
        if not loc:
            return True
        return self.location(job)[0] or bool(re.search(r"\d+ locations?|multiple", loc, re.I))


# --------------------------------------------------------------------------- dedupe
CO_SUFFIX = re.compile(r"\b(ltda|s a|sa|inc|llc|ltd|brasil|brazil|group|grupo|do brasil|company|corp|corporation|the|rh|consultoria)\b")


def co_key(s):
    s = sq(re.sub(r"\(.*?\)", " ", s or ""))
    s = CO_SUFFIX.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def title_key(s):
    s = sq(s)
    return re.sub(r"\b(pleno|junior|jr|senior|sr|remote|remoto|home office|rj|rio de janeiro|brazil|brasil|m f|f m|pcd)\b", " ", s).strip()


def similar(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if len(min(a, b, key=len)) >= 5 and (a in b or b in a):
        return 0.92
    return difflib.SequenceMatcher(None, a, b).ratio()


class Applied:
    """Previously applied jobs: applied_index.txt + APPLICATIONS.md rows. Fuzzy company+title and id match."""

    def __init__(self, paths=None):
        self.entries = []  # (co_key, title_key)
        self.blob = ""
        for p, kind in (paths or [(APPLIED_TXT, "txt"), (APPLICATIONS_MD, "md")]):
            try:
                text = Path(p).read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                log(f"dedupe source missing {p}: {e}")
                continue
            self.blob += "\n" + text
            self._parse(text, kind)

    def _add(self, line):
        line = re.sub(r"\s*\((?:never|skip)\)\s*$", "", line.strip())
        line = re.sub(r",\s*(LinkedIn|Indeed|InfoJobs|Gupy|Vagas|Catho)\b.*$", "", line)
        line = re.sub(r"\s*\((?:InfoJobs|LinkedIn|Gupy)[^)]*\)\s*$", "", line)
        if "," not in line:
            return
        c, t = line.split(",", 1)
        if c.strip() and t.strip():
            self.entries.append((co_key(c), title_key(t)))

    def _parse(self, text, kind):
        for ln in text.splitlines():
            if kind == "txt":
                self._add(ln)
            else:
                if ln.startswith("|"):
                    cols = [x.strip() for x in ln.strip().strip("|").split("|")]
                    if len(cols) >= 2 and re.match(r"\d{4}-\d{2}-\d{2}", cols[0]):
                        self._add(cols[1])
                elif ln.lstrip().startswith("- ") and "," in ln:
                    self._add(ln.lstrip()[2:])

    def match(self, job):
        jid = str(job.get("id") or "")
        if len(jid) >= 6 and re.search(rf"(?<![0-9A-Za-z]){re.escape(jid)}(?![0-9A-Za-z])", self.blob):
            return "id in applied log"
        m = re.search(r"(\d{7,})", job.get("url", "") + " " + job.get("apply_url", ""))
        if m and re.search(rf"(?<!\d){m.group(1)}(?!\d)", self.blob):
            return "url id in applied log"
        ck, tk = co_key(job.get("company")), title_key(job.get("title"))
        for ec, et in self.entries:
            if similar(ck, ec) >= 0.85 and similar(tk, et) >= 0.8:
                return f"applied: {ec} / {et}"
        return None


class Seen:
    def __init__(self, path=None):
        self.path = path or HERE / "seen.json"
        try:
            self.d = json.loads(Path(self.path).read_text(encoding="utf-8"))
        except Exception:
            self.d = {}

    @staticmethod
    def key(job):
        return f"{job.get('ats')}:{job.get('id')}" if job.get("id") else f"t:{co_key(job.get('company'))}|{title_key(job.get('title'))}"

    @staticmethod
    def key2(job):
        return f"t:{co_key(job.get('company'))}|{title_key(job.get('title'))}"

    def has(self, job):
        return self.key(job) in self.d or self.key2(job) in self.d

    def add(self, job, today):
        for k in {self.key(job), self.key2(job)}:
            self.d.setdefault(k, {"first_seen": today, "company": job.get("company"), "title": job.get("title")})

    def save(self):
        Path(self.path).write_text(json.dumps(self.d, ensure_ascii=False, indent=0), encoding="utf-8")


# --------------------------------------------------------------------------- orchestration
def load_json(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def select(companies, only=None, company=None):
    out = []
    for c in companies:
        if c.get("disabled"):  # dead or forbidden source; reason in c["disabled"]
            continue
        if only and c["ats"] not in only:
            continue
        if company and company.lower() not in c["name"].lower():
            continue
        out.append(c)
    return out


def fetch_company(co, http, want=None):
    fn = FETCHERS.get(co["ats"])
    if not fn:
        return None, f"no fetcher for ats={co['ats']}"
    try:
        return fn(co, http, want), None
    except Exception as e:  # never fatal
        return None, f"{type(e).__name__}: {e}"


def process(jobs, flt, applied, seen, days, today=None):
    """Pure pipeline: filter -> dedupe. Returns (passed, new, dropped_stats)."""
    drops, passed, new = {}, [], []
    for j in jobs:
        ok, reason, track, kw = flt.evaluate(j, days, today)
        if not ok:
            key = re.sub(r"[:(].*", "", reason).strip()
            drops[key] = drops.get(key, 0) + 1
            continue
        j["track"], j["keyword"], j["reason"] = track, kw, f"{track} ({kw}); {reason}"
        passed.append(j)
        a = applied.match(j)
        if a:
            drops["already applied"] = drops.get("already applied", 0) + 1
            continue
        if seen.has(j):
            drops["seen before"] = drops.get("seen before", 0) + 1
            continue
        new.append(j)
    return passed, new, drops


TRACK_ORDER = ["procurement", "recruiting", "assistant", "data_ai"]


def sort_jobs(jobs):  # track, then recency desc (undated last)
    return sorted(jobs, key=lambda j: (TRACK_ORDER.index(j["track"]) if j["track"] in TRACK_ORDER else 9,
                                       -(dt.date.fromisoformat(j["posted"]).toordinal() if j.get("posted") else 0)))


def write_outputs(new, stats, today):
    OUT.mkdir(exist_ok=True)
    new = sort_jobs(new)
    jl = OUT / f"{today}_candidates.jsonl"
    with jl.open("w", encoding="utf-8") as f:
        for j in new:
            row = {k: v for k, v in j.items() if not k.startswith("_")}
            row["description_text"] = row["description_text"][:1500]
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    md = [f"# Job digest {today}", "",
          f"Fetched {stats['fetched']} | passed filters {stats['passed']} | new {len(new)} | window {stats['days']} days", ""]
    cur = None
    for j in new:
        if j["track"] != cur:
            cur = j["track"]
            md += [f"## {cur}", ""]
        md.append(f"- **{j['company']}** - {j['title']} | {j.get('location') or '?'} | posted {j.get('posted') or 'n/a'} | "
                  f"{j['ats']}\n  {j.get('apply_url') or j.get('url')}\n  {j['reason']}")
    if not new:
        md.append("_No new candidates._")
    dg = OUT / f"{today}_digest.md"
    dg.write_text("\n".join(md) + "\n", encoding="utf-8")
    return jl, dg


def cmd_run(a):
    today = dt.date.today().isoformat()
    cfg = load_json("filters.json")
    flt = Filters(cfg)
    companies = select(load_json("companies.json"), set(a.only.split(",")) if a.only else None, a.company)
    companies = [c for c in companies if c["ats"] != "unknown"]
    if a.skip_unverified:
        companies = [c for c in companies if c.get("verified")]
    http = Http()
    jobs, errors = [], []
    per_co = {}

    def work(co):
        res, err = fetch_company(co, http, flt.prefilter)
        return co, res, err

    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for co, res, err in ex.map(work, companies):
            if err or res is None:
                errors.append(f"{co['name']} ({co['ats']}): {err}")
                continue
            per_co[co["name"]] = len(res)
            jobs.extend(res)
    if a.alerts:
        try:
            import alerts
            al = alerts.fetch_alert_jobs(days=a.days)
            log(f"alert e-mails -> {len(al)} jobs")
            jobs.extend(al)
        except Exception as e:
            errors.append(f"alerts: {type(e).__name__}: {e}")
    applied, seen = Applied(), Seen()
    # dedupe within run
    uniq, keys = [], set()
    for j in jobs:
        k = (j["ats"], j["id"]) if j["id"] else (co_key(j["company"]), title_key(j["title"]))
        if k in keys:
            continue
        keys.add(k)
        uniq.append(j)
    passed, new, drops = process(uniq, flt, applied, seen, a.days)
    stats = {"fetched": len(uniq), "passed": len(passed), "new": len(new), "days": a.days,
             "companies_polled": len(per_co), "errors": len(errors), "drops": drops, "http": http.stats}
    jl, dg = write_outputs(new, stats, today)
    if not a.no_save:
        for j in new:
            seen.add(j, today)
        seen.save()
        (OUT / "last_run.json").write_text(json.dumps({"date": today, **stats, "errors_list": errors[:50],
                                                       "per_company": per_co}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))
    for e in errors:
        print("ERR", e)
    print(f"candidates: {jl}\ndigest: {dg}")
    for j in sort_jobs(new)[:10]:
        print(f"  [{j['track']}] {j['company']} | {j['title']} | {j['location']} | {j['apply_url']}")


def cmd_verify(a):
    path = HERE / "companies.json"
    companies = json.loads(path.read_text(encoding="utf-8"))
    sel = select(companies, set(a.only.split(",")) if a.only else None, a.company)
    http = Http()
    now = dt.date.today().isoformat()

    def work(co):
        if co["ats"] == "unknown":
            return co, None, "no ATS identified"
        res, err = fetch_company(co, http, lambda j: False)
        return co, res, err

    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for co, res, err in ex.map(work, sel):
            if co["ats"] == "unknown":
                co["verified"] = None
                continue
            ok = res is not None and (res.listed > 0 or len(res) > 0)
            co["verified"], co["verified_at"] = bool(ok), now
            co["last_count"] = (res.listed or len(res)) if res is not None else 0
            if err:
                co["verify_error"] = err
            else:
                co.pop("verify_error", None)
            print(f"{'OK ' if ok else 'BAD'} {co['ats']:<16} {co['name']:<34} jobs={co['last_count']}")
    path.write_text(json.dumps(companies, ensure_ascii=False, indent=1), encoding="utf-8")
    print(http.stats)


def cmd_stats(a):
    companies = load_json("companies.json")
    by = {}
    for c in companies:
        d = by.setdefault(c["ats"], {"total": 0, "verified": 0, "failed": 0, "untested": 0})
        d["total"] += 1
        v = c.get("verified")
        d["verified" if v else ("failed" if v is False else "untested")] += 1
    print(f"{'ats':<16}{'total':>6}{'ok':>6}{'bad':>6}{'untested':>9}")
    for k, d in sorted(by.items()):
        print(f"{k:<16}{d['total']:>6}{d['verified']:>6}{d['failed']:>6}{d['untested']:>9}")
    print(f"companies: {len(companies)}")
    print(f"seen.json entries: {len(Seen().d)}")
    lr = HERE / "out" / "last_run.json"
    if lr.exists():
        d = json.loads(lr.read_text(encoding="utf-8"))
        print("last run:", {k: d[k] for k in ("date", "fetched", "passed", "new", "days", "companies_polled", "errors")})


def main(argv=None):
    ap = argparse.ArgumentParser(prog="poll.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--days", type=int, default=7)
    r.add_argument("--only")
    r.add_argument("--company")
    r.add_argument("--alerts", action="store_true", help="also parse Gmail job-alert e-mails (alerts.py)")
    r.add_argument("--no-save", action="store_true", help="do not update seen.json / last_run.json")
    r.add_argument("--skip-unverified", action="store_true", help="only poll entries that verify marked OK")
    v = sub.add_parser("verify")
    v.add_argument("--only")
    v.add_argument("--company")
    sub.add_parser("stats")
    a = ap.parse_args(argv)
    {"run": cmd_run, "verify": cmd_verify, "stats": cmd_stats}[a.cmd](a)


if __name__ == "__main__":
    main()
