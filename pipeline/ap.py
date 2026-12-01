"""Auto-apply CLI. Each command sends a tiny script to browser-harness; output stays short to save tokens.

  python ap.py open   --url URL                      navigate the working tab
  python ap.py route  --job LINKEDIN_ID              print title + apply route of a LinkedIn job
  python ap.py start  --url ATS_POSTING_URL                 entry flow (adapter), prints contract hint
  python ap.py snap   [--empty]                          compact field/button list for the LLM
  python ap.py act    --json '[{"id":"ap3","type":"x"}]' | --plan file.json
  python ap.py fill   --job ID [--lang pt|en] [--contract clt|pj] [--currency usd]
  python ap.py answer --label "question text" (--text T | --choose REGEX [REGEX...])   save to the answer cache
  python ap.py submit --job ID --company C --title T [--ats NAME]
  python ap.py google [--url ats-domain-part]   after clicking the site's "Sign in with Google": chooser + consent
  python ap.py click  --texts "Sim" "Avançar"   real clicks by exact visible text (buttons first, then tiles/leaves)
  python ap.py page   [--text START] [--n 1500] visible text from START (cheap read instead of a screenshot)
  python ap.py shot                             screenshot -> prints the PNG path (Read it)
  python ap.py tabs [--url PART]                list our profile's tabs (* = pinned) / pin the one open tab whose URL contains PART
  python ap.py newtab [--url URL]               leave the current tab open (blocked form) and pin a new one
  python ap.py opts   --id apN [--text SEARCH]  open a combo (type SEARCH if given) and print its options
  python ap.py call   --expr "tv_add_experiences(0)"  run an adapter/engine function on the current page
  python ap.py mailcode --from SENDER_OR_DOMAIN [--minutes 20]   Gmail in Firefox (the candidate's address from config/profile.json, /mail/u/0/; --chrome = Chrome u/1) -> prints only the code / first confirm link
  --resume FILE (fill/start/upload/submit)      attach a tailored CV; cv_guard.py refuses anything that is not current
  python ap.py upload --text "<label regex>" --lang pt|en   click the upload control (file chooser intercepted) or find input[type=file] (iframes too), set the resume
  python ap.py resolve --url <himalayas job url>   Apply now -> "I'm ready to apply" -> follow -> prints the final ATS URL (or CLOSED)
  python ap.py mail search --q "<gmail query>" [--n 10] | read --q Q [--i 0] | links --q Q --match REGEX   Gmail in Firefox, candidate's address only
  python ap.py call --expr "ih_full({})"           InHire: language PT, phone/country/city, radios, page 2 diversity, questionnaire tab -> prints the questions
  python ap.py dupe  --company C --title T [--mail]          already applied? log + monitor queue (+ Gmail with --mail)
  python ap.py quick --url U [--company C --title T] [--mail] [--force]   ONE turn: dupe check -> open -> one-click hook
                     (empregos.com.br) -> verify -> log; other sites: start + fill, prints only the gaps
  python ap.py batch --plan urls.txt [--mail]   quick for each line "URL [| company | title]"; one summary table
Every command runs in OUR pinned tab (pin.py): other sessions' switch_tab cannot move it, and theirs are never touched.
Concurrency: AP_TAB=<name> (or --tab name) gives this agent its own harness daemon + its own Chrome tab (state: tabs.json);
AP_AGENT=<name> makes `submit` log to _work/tonight/logs/<name>.md instead of APPLICATIONS.md.
CPF: comes from Credential Manager ('autoapply-cpf'), reaches the browser session only as AP_CPF (never stored in files).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import re

PIPE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(PIPE)
sys.path.insert(0, PIPE)
os.environ["AP_PIPE"] = PIPE  # engine.py / tabbind.py run inside browser-harness and find the kit through this


def _cfg():
    with open(os.path.join(KIT, "config", "profile.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _resume(lang):
    p = _cfg()["resume"][(lang or "pt").lower()]
    return p if os.path.isabs(p) else os.path.join(KIT, p)


def secrets_env():
    """Secrets live in Windows Credential Manager (keyring); they reach the browser session only as env vars."""
    out = {}
    try:
        import keyring
        c = _cfg()
        for var, (svc, user) in {"AP_LI_PW": ("autoapply-linkedin", c.get("login_email") or c["email"]),
                                 "AP_DOCS": ("autoapply-docs", c["email"]),
                                 "AP_CPF": ("autoapply-cpf", "cpf")}.items():
            v = keyring.get_password(svc, user)
            if v:
                out[var] = v
    except Exception:
        pass
    return out


TAB = ""
PIN_NEW = ""  # may this command create our pinned tab? (pin.py)


def run(code, timeout=600):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", **secrets_env())
    if TAB:  # one harness daemon (and dedicated tab) per agent; tabbind.py re-attaches to exactly that target
        env["BU_NAME"] = "ap-" + TAB
        env["AP_TAB"] = TAB
        code = f"exec(open(r'{PIPE}\\tabbind.py', encoding='utf-8').read())\n" + code
    else:  # default daemon (shared by all sessions): pin our own tab
        env["AP_PIN_NEW"] = PIN_NEW
        code = f"exec(open(r'{PIPE}\\pin.py', encoding='utf-8').read())\n" + code
    exe = shutil.which("browser-harness") or "browser-harness"
    r = subprocess.run([exe], input=code, text=True, encoding="utf-8", capture_output=True, env=env, timeout=timeout)
    out = (r.stdout or "").strip()
    print(out[-6000:])
    if r.returncode:
        print((r.stderr or "")[-1500:])


def run_capture(code, timeout=600):
    """Like run(), but returns stdout instead of printing it."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", **secrets_env())
    if TAB:
        env["BU_NAME"] = "ap-" + TAB
        env["AP_TAB"] = TAB
        code = "exec(open(" + repr(os.path.join(PIPE, "tabbind.py")) + ", encoding='utf-8').read())" + chr(10) + code
    else:
        env["AP_PIN_NEW"] = PIN_NEW
        code = "exec(open(" + repr(os.path.join(PIPE, "pin.py")) + ", encoding='utf-8').read())" + chr(10) + code
    exe = shutil.which("browser-harness") or "browser-harness"
    r = subprocess.run([exe], input=code, text=True, encoding="utf-8", capture_output=True, env=env, timeout=timeout)
    return (r.stdout or "") + (chr(10) + (r.stderr or "")[-800:] if r.returncode else "")


def quick_one(eng, j, args):
    """dupe check -> open (meta) -> one-click hook or start+fill. Returns a summary dict; prints only short lines."""
    import fast
    out = {"url": j["url"], "company": j.get("company", ""), "title": j.get("title", "")}
    if not (out["company"] and out["title"]):
        txt = run_capture(eng + f"quick_meta({j['url']!r})")
        m = re.search(r"^META:(.*)$", txt, re.M)
        meta = json.loads(m.group(1)) if m else {}
        out["company"] = out["company"] or meta.get("company", "")
        out["title"] = out["title"] or meta.get("title", "")
    if not args.get("force"):
        hits = fast.dupe_url(j["url"])
        if not hits and out["company"]:
            hits = fast.dupe(out["company"], out["title"], args.get("mail"))
        if hits:
            out.update(status="duplicate", match=hits[0][1][:160])
            return out
        if not out["company"]:  # cannot prove it is new: never click blind
            out.update(status="unknown_company", detail="pass --company/--title (or a 'URL | company | title' line)")
            return out
    qa = dict(args, url=j["url"], company=out["company"], title=out["title"])
    txt = run_capture(eng + f"quick({qa!r})")
    m = re.search(r"^RESULT:(.*)$", txt, re.M)
    res = json.loads(m.group(1)) if m else {"status": "error"}
    out["status"] = res.get("status", "error")
    if out["status"] == "needs_form":  # the fill output (gaps) is what the agent needs next
        out["gaps"] = txt[m.end():].strip()[-3000:] if m else txt[-3000:]
    elif out["status"] == "error":
        out["detail"] = txt.strip()[-600:]
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("cmd")
    a.add_argument("sub", nargs="?")
    a.add_argument("--empty", action="store_true")
    a.add_argument("--chrome", action="store_true")
    for k in ("url", "job", "lang", "contract", "currency", "company", "title", "ats", "label", "text", "plan", "json", "track", "tab", "from", "minutes", "q", "match", "resume"):
        a.add_argument("--" + k)
    a.add_argument("--choose", nargs="+")
    a.add_argument("--mail", action="store_true")
    a.add_argument("--force", action="store_true")
    a.add_argument("--texts", nargs="+")
    a.add_argument("--expr")
    a.add_argument("--id")
    a.add_argument("--n", type=int, default=None)
    a.add_argument("--i", type=int, default=0)
    args = vars(a.parse_args())
    global TAB, PIN_NEW
    TAB = re.sub(r"[^A-Za-z0-9_-]", "", args.get("tab") or os.environ.get("AP_TAB", ""))[:40]
    if TAB:
        os.environ["AP_TAB"] = TAB
    PIN_NEW = ("fresh" if args["cmd"] == "newtab" else "lazy" if args["cmd"] == "tabs" else
               "1" if args["cmd"] in ("open", "route", "quick", "batch", "resolve") or (args["cmd"] == "start" and args["url"]) or
               (args["cmd"] == "mailcode" and args["chrome"]) else "")
    eng = f"exec(open(r'{PIPE}\\engine.py', encoding='utf-8').read())\n"
    if args["cmd"] in ("fill", "start", "quick", "batch", "upload", "act", "submit", "call"):  # user 2026-11-24: always the current CV
        try:
            import cv_guard
        except ImportError:  # the kit has no guard
            cv_guard = None
        if cv_guard:
            for name, st in cv_guard.ensure_current().items():
                if st != "current":
                    print("CV GUARD:", st, name)
            if args.get("resume"):
                ok, why = cv_guard.allowed(args["resume"])
                if not ok:
                    sys.exit(f"CV GUARD: refused {args['resume']}: {why}")
        if args.get("resume"):
            os.environ["AP_RESUME"] = os.path.abspath(args["resume"])
    if args["cmd"] == "open":
        run(f"goto_url({args['url']!r}); wait_for_load(); import time; time.sleep(5); print(js('location.href')[:150])")
    elif args["cmd"] == "newtab":  # the next job gets a clean tab; the current one stays open for the user
        run(f"goto_url({args['url']!r}); wait_for_load(); import time; time.sleep(5); print(js('location.href')[:150])" if args["url"] else "print('new tab')")
    elif args["cmd"] == "dupe":
        import fast
        hits = fast.dupe(args["company"] or "", args["title"] or "", args["mail"])
        print("DUPLICATE" if hits else "NEW", f"({len(hits)} match)" if hits else "")
        for src, line in hits[:8]:
            print(f"  [{src}] {line}")
    elif args["cmd"] in ("quick", "batch"):
        import fast
        jobs = fast.batch_lines(args["plan"]) if args["cmd"] == "batch" else [{"url": args["url"], "company": args["company"] or "", "title": args["title"] or ""}]
        rows = []
        for j in jobs:
            r = quick_one(eng, j, args)
            rows.append(r)
            if args["cmd"] == "quick":
                print(json.dumps(r, ensure_ascii=False))
        if args["cmd"] == "batch":
            for r in rows:
                print(f"{r['status']:<14} {r.get('company','')[:28]:<28} {r.get('title','')[:50]:<50} {r['url'][:70]}")
    elif args["cmd"] == "route":
        run(f"JOB_ID, DESC_CHARS = {args['job']!r}, 0\nexec(open(r'{PIPE}\\open_job.py', encoding='utf-8').read())")
    elif args["cmd"] == "fill":
        run(eng + f"fill({args!r})")
    elif args["cmd"] in ("snap", "act"):
        if args["cmd"] == "act" and args.get("json"):
            # {"id":..,"secret":"<keyring service>"} (user = profile e-mail) or {"id":..,"secret":"env:AP_CPF"}:
            # the value goes to the browser through an env var only, so it never appears in a command line or output.
            plan = json.loads(args["json"])
            for n, x in enumerate(plan):
                if isinstance(x, dict) and "secret" in x:
                    src = x.pop("secret")
                    if src.startswith("env:"):
                        x["secret_env"] = src[4:]
                    else:
                        import keyring
                        v = keyring.get_password(src, _cfg()["email"])
                        if not v:
                            sys.exit(f"no keyring entry for {src!r} (user {_cfg()['email']})")
                        os.environ[f"AP_SECRET_{n}"] = v
                        x["secret_env"] = f"AP_SECRET_{n}"
            args["json"] = json.dumps(plan)
        run(eng + f"{args['cmd']}({args!r})")
    elif args["cmd"] == "start":
        run(eng + f"start({args!r})")
    elif args["cmd"] == "google":  # after clicking the site's "Sign in with Google": chooser + consent, back to the ATS tab
        run(eng + f"exec(open(r'{PIPE}\\adapters\\sso.py', encoding='utf-8').read())\ngoogle_sso({(args['url'] or '')!r})")
    elif args["cmd"] == "click":
        run(eng + f"[print(t, '->', click_text(t)) for t in {args['texts']!r}]\nprint(js('location.href')[:120])")
    elif args["cmd"] == "page":
        run(eng + f"print(js('location.href')[:120]); print(page_text({(args['text'] or '')!r}, {args['n'] or 1500}))")
    elif args["cmd"] == "shot":
        run("print(capture_screenshot())")
    elif args["cmd"] == "tabs":
        run(eng + (f"print(switch_to({args['url']!r}), js('location.href')[:120])" if args["url"] else "[print(t) for t in tabs()]"))
    elif args["cmd"] == "opts":  # open a combo, optionally type a search, print the visible options
        typed = (f"js('(() => {{ const e = document.activeElement; if (e && e.select) e.select(); }})()'); press_key('Delete'); "
                 f"cdp('Input.insertText', text={args['text']!r}); time.sleep(2)\n") if args["text"] else ""
        run(eng + f"js(DEEP); scan(); click({args['id']!r}); time.sleep(0.8)\n" + typed + "print(visible_options()); press_key('Escape')")
    elif args["cmd"] == "call":  # loads the adapter for the current URL (and sso helpers), then evaluates the expression
        sso = os.path.join(PIPE, "adapters", "sso.py")
        run(eng + f"load_adapter(); exec(open({sso!r}, encoding='utf-8').read())\njs(DEEP); scan()\nr = {args['expr']}\nprint(str(r)[:600] if r is not None else 'done')")
    elif args["cmd"] == "mailcode":
        if not args["from"]:
            sys.exit("mailcode needs --from SENDER_OR_DOMAIN")
        if args["chrome"]:  # fallback: Gmail in Chrome at /mail/u/1/
            run(eng + f"mailcode({args['from']!r}, {int(args['minutes'] or 20)})")
        else:  # default: Firefox via BiDi, own new tab, only that tab is closed
            r = subprocess.run([sys.executable, os.path.join(PIPE, "ffmail.py"), args["from"], str(int(args["minutes"] or 20))],
                               capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"), timeout=300)
            print((r.stdout or "").strip()[-1500:] or (r.stderr or "")[-600:])
    elif args["cmd"] == "upload":
        path = os.environ.get("AP_RESUME") or _resume(args["lang"])
        if not args["text"]:
            sys.exit("upload needs --text <label regex of the upload control or input name>")
        run(eng + f"print(upload_any({args['text']!r}, {path!r}))")
    elif args["cmd"] == "resolve":
        if not args["url"]:
            sys.exit("resolve needs --url <himalayas job url>")
        run(eng + f"print(resolve_himalayas({args['url']!r}))")
    elif args["cmd"] == "mail":  # Firefox only (candidate's Gmail); never Chrome Gmail
        sub = args["sub"]
        if sub not in ("search", "read", "links") or not args["q"]:
            sys.exit('usage: mail search|read|links --q "<gmail query>" [--n N] [--i N] [--match REGEX]')
        cmd = [sys.executable, os.path.join(PIPE, "ffgmail.py"), sub, "--q", args["q"], "--n", str(args["n"] or 10), "--i", str(args["i"])]
        if args["match"]:
            cmd += ["--match", args["match"]]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"), timeout=300)
        print((r.stdout or "").strip()[-6000:] or (r.stderr or "")[-600:])
    elif args["cmd"] == "submit":
        run(eng + f"submit({args!r})")
    elif args["cmd"] == "answer":
        g = {}
        exec(open(os.path.join(PIPE, "profile.py"), encoding="utf-8").read(), g)
        import locks
        path = os.path.join(PIPE, "answers_cache.json")
        spec = {"text": args["text"]} if args["text"] else {}
        if args["choose"]:
            spec["choose"] = args["choose"]
        locks.update_json(path, lambda c: c.__setitem__(g["norm"](args["label"])[:160], spec))
        print("cached:", g["norm"](args["label"])[:80], "->", spec)


if __name__ == "__main__":
    main()
