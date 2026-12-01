"""Fast paths: fewer agent turns per application (2026-11-22). A model turn costs ~10-30 s plus tokens, an ap.py call
~1.3 s, so the win is doing a whole step in ONE command that prints ONE short line.

  ap.py dupe  --company C --title T [--mail]     already applied? (APPLICATIONS.md + monitor queue [+ Gmail])
  ap.py quick --url U [--company C --title T] [--mail] [--force]
        dupe check -> open -> adapter one-shot (QUICK hook) -> verify -> log row -> one JSON line.
        Boards without a one-shot hook fall back to start + fill and print only the gaps.
  ap.py batch --plan urls.txt [--mail]            quick for every line "URL [| company | title]", one summary table

Pure-Python parts (dupe) are importable and tested in test_fast.py; browser parts run inside browser-harness via
engine.quick()."""
import difflib
import json
import os
import re
import unicodedata

PIPE = os.path.dirname(os.path.abspath(__file__))
# Works both in the author's tree (_work/pipeline -> ../../APPLICATIONS.md) and in the kit (pipeline -> ../data/...).
LOGS = [p for p in (os.path.join(PIPE, "..", "..", "APPLICATIONS.md"), os.path.join(PIPE, "..", "data", "APPLICATIONS.md"))
        if os.path.exists(p)]
QUEUE = os.path.join(PIPE, "..", "feeds", "out", "queue.jsonl")
STOP = {"de", "da", "do", "das", "dos", "e", "em", "a", "o", "the", "of", "and", "for", "-", "|", "ltda", "sa", "s/a",
        "pessoa", "rj", "rio", "janeiro", "remoto", "remote", "hibrido", "presencial", "pleno", "senior", "sr", "jr",
        "junior", "ii", "i", "iii"}


def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def toks(s):
    return {t for t in norm(s).split() if t not in STOP and len(t) > 1}


def company_hit(company, text):
    """Company tokens (ignoring legal suffixes) all present in the text."""
    ct = toks(company)
    return bool(ct) and ct <= toks(text)


def title_score(title, text):
    a, b = toks(title), toks(text)
    if not a:
        return 0.0
    overlap = len(a & b) / len(a)
    return max(overlap, difflib.SequenceMatcher(None, " ".join(sorted(a)), " ".join(sorted(a & b))).ratio() * overlap)


def url_ids(url):
    """Job ids in a posting URL (6+ digit runs), e.g. empregos.com.br/vaga/12042920/... -> ['12042920']."""
    return re.findall(r"(?<!\d)\d{6,}(?!\d)", url or "")


def dupe_url(url, logs=None):
    """Log lines that mention the posting's id (cheapest and safest check: no company/title parsing needed)."""
    ids = url_ids(url)
    hits = []
    for path in (logs if logs is not None else LOGS):
        for line in open(path, encoding="utf-8", errors="ignore"):
            if line.startswith("|") and any(i in line for i in ids):
                hits.append(("log-id", line.strip()[:220]))
    return hits


def dupe_local(company, title, logs=None, queue=QUEUE):
    """-> list of (source, line) where the company matches and the title overlaps >= 0.6 (or no title given)."""
    hits = []
    for path in (logs if logs is not None else LOGS):
        for line in open(path, encoding="utf-8", errors="ignore"):
            if line.startswith("|") and company_hit(company, line) and (not title or title_score(title, line) >= 0.6):
                hits.append(("log", line.strip()[:220]))
    if queue and os.path.exists(queue):
        for line in open(queue, encoding="utf-8", errors="ignore"):
            try:
                j = json.loads(line)
            except ValueError:
                continue
            if j.get("status") in ("applied", "go") and company_hit(company, j.get("company", "")) and \
                    (not title or title_score(title, j.get("title", "")) >= 0.6):
                hits.append(("queue", f"{j.get('company')} | {j.get('title')} | {j.get('status')}"))
    return hits


def dupe_mail(company, title):
    """Gmail (Firefox) search for application confirmations from/about the company. Returns subject lines."""
    import subprocess
    import sys
    q = f'"{company}" (candidatura OR application OR inscrição OR inscricao OR applied)'
    r = subprocess.run([sys.executable, os.path.join(PIPE, "ffgmail.py"), "search", "--q", q, "--n", "8"],
                       capture_output=True, text=True, encoding="utf-8", timeout=90)
    out = []
    for line in (r.stdout or "").splitlines():
        if re.match(r"^\d+:", line) and company_hit(company, line):
            if not title or title_score(title, line) >= 0.5 or re.search(r"candidatura|application|inscri", norm(line)):
                out.append(("gmail", line.strip()[:200]))
    return out


def dupe(company, title, mail=False):
    hits = dupe_local(company, title)
    if mail:
        try:
            hits += dupe_mail(company, title)
        except Exception as e:  # Firefox closed etc.: never block on the mail check
            hits.append(("gmail-error", str(e)[:120]))
    return hits


def batch_lines(path):
    """'URL [| company | title]' per line; blank lines and # comments skipped."""
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        out.append({"url": parts[0], "company": parts[1] if len(parts) > 1 else "", "title": parts[2] if len(parts) > 2 else ""})
    return out
