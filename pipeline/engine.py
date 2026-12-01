# Auto-apply engine. Exec'd inside browser-harness by ap.py (helpers js, cdp, click_at_xy, press_key are globals).
# fill: scan the current page, answer every field from cache/rules, write a review file, never submit.
# submit: click the final button, read the confirmation, log to APPLICATIONS.md.
import datetime
import json
import os
import re
import time

PIPE = os.environ["AP_PIPE"]  # set by ap.py
KIT = os.path.dirname(PIPE)
import sys
if PIPE not in sys.path:
    sys.path.insert(0, PIPE)
import locks
AGENT = re.sub(r"[^A-Za-z0-9_-]", "", os.environ.get("AP_AGENT", ""))[:40]
exec(open(os.path.join(PIPE, "profile.py"), encoding="utf-8").read())
exec(open(os.path.join(PIPE, "rules.py"), encoding="utf-8").read())
DEEP = open(os.path.join(PIPE, "deep.js"), encoding="utf-8").read()
try:  # a covered Chrome window makes the tab hidden: clicks miss and smooth scrolling never ends (2026-11-24)
    cdp("Emulation.setFocusEmulationEnabled", enabled=True)
except Exception:
    pass
SCAN = open(os.path.join(PIPE, "scan.js"), encoding="utf-8").read()
BAD_LABEL = r"^\(?(obrigatorio|opcional|optional|required)\)?$|campo de preenchimento obrigatorio|^anexar$"


def scan():
    """js(SCAN) + label repair: when a label is a badge/error text or is shared by 3+ fields (DBC 'Anexar', TOTVS
    'Opcional' / 'Campo de preenchimento obrigatório'), use the field's placeholder instead."""
    fs = js(SCAN)
    counts = {}
    for f in fs:
        if f["kind"] not in ("radio", "checkbox"):
            counts[f["label"]] = counts.get(f["label"], 0) + 1
    for f in fs:
        bad = re.search(BAD_LABEL, norm(f["label"])) or (counts.get(f["label"], 0) >= 3 and f["kind"] not in ("radio", "checkbox"))
        if bad and (f.get("ph") or "").strip():
            f["label"] = f["ph"].strip().rstrip("*").strip()
    return fs


OPTS_JS = """[...document.querySelectorAll('[role=option], mat-option, [role=listbox] li, [class*=option], .dropdown-item, li[class*=item]')]
  .filter(e => e.getBoundingClientRect().height > 0 && e.children.length < 2 && (e.textContent||'').trim()).map(e => (e.textContent||'').trim())"""


def el(i):
    return f"window.__deep.all().find(e => e.dataset && e.dataset.apid === '{i}')"


def xy_of(i, use_label=False):
    return js(f"""(() => {{ const e = {el(i)}; let t = e;
      if ({str(use_label).lower()}) {{ const l = (e.labels && e.labels[0]) || e.closest('label');
        if (l && l.getBoundingClientRect().height > 0) t = l; else if (e.getBoundingClientRect().height === 0) t = e.parentElement; }}
      t.scrollIntoView({{block:'center',behavior:'instant'}}); const r = t.getBoundingClientRect();
      return [r.x + Math.min(r.width / 2, {12 if use_label else 10000}), r.y + r.height / 2]; }})()""")


def set_text(i, v):
    js(f"(() => {{ const e = {el(i)}; e.scrollIntoView({{block:'center',behavior:'instant'}}); e.focus(); if (e.select) e.select(); }})()")
    time.sleep(0.2)
    press_key("Delete")
    cdp("Input.insertText", text=v)
    time.sleep(0.35)
    press_key("End")  # a real key event: some forms (Pandapé) only enable buttons/counters on keyup
    js(f"(() => {{ const e = {el(i)}; e.dispatchEvent(new Event('input', {{bubbles:true}})); e.dispatchEvent(new Event('change', {{bubbles:true}})); e.blur(); }})()")
    time.sleep(0.3)
    return js(f"{el(i)}.value")


def set_native(i, v):
    js(f"""(() => {{ const e = {el(i)}; const d = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value');
      d.set.call(e, {json.dumps(v)}); e.dispatchEvent(new Event('input', {{bubbles:true}})); e.dispatchEvent(new Event('change', {{bubbles:true}})); }})()""")
    return js(f"{el(i)}.value")


def pick(opts, prefs):
    for p in prefs:
        for o in opts:
            if re.search(p, norm(o)):
                return o
    return None


def click(i, label=False):
    x, y = xy_of(i, label)
    time.sleep(0.3)
    click_at_xy(x, y)
    time.sleep(0.8)


def set_check(i, want):
    """Label click first; some sites (Jobbol) ignore label clicks, so fall back to clicking the box itself."""
    if bool(js(f"{el(i)}.checked")) != want:
        click(i, label=True)
    if bool(js(f"{el(i)}.checked")) != want:
        click(i, label=False)


def choose_select(f, prefs):
    o = pick(f["opts"], prefs)
    if not o:
        return None
    js(f"""(() => {{ const s = {el(f['id'])}; const o = [...s.options].find(o => o.text.trim() === {json.dumps(o)});
      s.value = o.value; s.dispatchEvent(new Event('change', {{bubbles:true}})); if (window.jQuery) jQuery(s).trigger('change'); }})()""")
    time.sleep(1.0)
    return o


def open_combo(f):
    """React-select (Greenhouse etc.) opens on its control box, not on the tiny inner input."""
    ctl = f"(({el(f['id'])}).closest('[class*=control]') || ({el(f['id'])}))"
    js(f"({ctl}).scrollIntoView({{block:'center',behavior:'instant'}})")
    time.sleep(0.3)
    x, y = js(f"(() => {{ const r = ({ctl}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(1.0)


def combo_opts(f):
    open_combo(f)
    o = js(OPTS_JS)[:60]
    press_key("Escape")
    time.sleep(0.4)
    return o


def choose_combo(f, prefs, typed=None):
    open_combo(f)
    opts = js(OPTS_JS)[:400]
    o = pick(opts, prefs)
    if not o and typed:  # autocompletes (DBC mat-autocomplete): clear the old text first, then type the search
        js(f"(() => {{ const e = {el(f['id'])}; e.focus(); if (e.select) e.select(); }})()")
        press_key("Delete")
        cdp("Input.insertText", text=typed)
        time.sleep(1.5)
        opts = js(OPTS_JS)[:400]
        o = pick(opts, prefs)
    sel = "[role=option], mat-option, [role=listbox] li, [class*=option], .dropdown-item, li[class*=item]"
    if not o:  # InHire-style suggestions are plain buttons/divs: exact-match short visible leaves
        broad = js("""[...document.querySelectorAll('button, li, div, span, a')].filter(e => e.getBoundingClientRect().height > 0 &&
          e.children.length < 3 && (e.textContent||'').trim().length > 1 && (e.textContent||'').trim().length < 60).map(e => (e.textContent||'').trim())""")
        o = next((x for p in prefs for x in broad if re.fullmatch(p, norm(x)) or norm(x) == p), None)
        if o:
            sel = "button, li, div, span, a"
    if not o:
        press_key("Escape")
        return None
    xy = js(f"""(() => {{ const t = [...document.querySelectorAll({json.dumps(sel)})]
      .filter(e => e.getBoundingClientRect().height > 0 && e.children.length < 2 && (e.textContent||'').trim() === {json.dumps(o)})[0];
      t.scrollIntoView({{block:'nearest',behavior:'instant'}}); const r = t.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()""")
    click_at_xy(xy[0], xy[1])
    time.sleep(1.0)
    if combo_value(f) != o:  # react-select multi menus ignore the click: type the option and press Enter
        js(f"({el(f['id'])}).focus()")
        open_combo(f)
        cdp("Input.insertText", text=o)
        time.sleep(1.0)
        press_key("Enter")
        time.sleep(0.8)
        press_key("Escape")
    v = combo_value(f)
    return o if v == o or o in v else (v or None)


def combo_value(f):
    return js(f"""(() => {{ const e = {el(f['id'])}; if (!e) return ''; const c = e.closest('[class*=control]');
      const sv = c ? [...c.querySelectorAll('[class*=single-value], [class*=multi-value__label]')].map(x => (x.innerText||'').trim()).join(' | ') : '';
      return sv || e.value || ''; }})()""")


def choose_radio(f, prefs):
    o = pick(f["opts"], prefs)
    if not o:
        return None
    i = f["ids"][f["opts"].index(o)]
    alive = lambda: js(f"!!({el(i)})")
    if not js(f"{el(i)}.checked"):
        click(i, label=True)
        if alive() and not js(f"{el(i)}.checked"):
            click(i, label=False)
    if not alive():  # re-rendered after the click (LinkedIn): confirm by the group's checked option text
        js(DEEP)
        g = [x for x in scan() if x["kind"] == "radio" and x["label"] == f["label"]]
        return o if g and g[0]["value"] == o else None
    return o if js(f"{el(i)}.checked") else None


def fix_salary_mask(i, amt, v):
    """Currency masks with cents turn '7000' into '70.00': retype with two extra zeros."""
    if re.search(r"[.,]\d{2}\s*$", v or ""):
        val = int(re.sub(r"\D", "", v)) / 100
        if abs(val - amt / 100) < 0.01:
            return set_text(i, str(amt * 100))
    return v


def apply_field(f, spec, ctx):
    k = f["kind"]
    if spec.get("unknown"):
        return None
    if k == "checkbox":
        want = spec.get("tick")
        if want is None:
            return None
        set_check(f["id"], want)
        return str(js(f"{el(f['id'])}.checked"))
    if k in ("select", "combo", "radio"):
        prefs = spec.get("choose") or ([re.escape(norm(spec["text"]))] if spec.get("text") else None)
        if not prefs:
            return None
        if k == "select":
            return choose_select(f, prefs)
        if k == "radio":
            return choose_radio(f, prefs)
        return choose_combo(f, prefs, spec.get("typed") or spec.get("text"))
    if k == "file":
        return None
    if k == "checkgroup":  # never type here: the text would land in whatever field has focus (Stone, 2026-11-24)
        prefs = spec.get("choose")
        o = pick(f.get("opts") or [], prefs) if prefs else None
        if not o or not f.get("ids"):
            return None
        i = f["ids"][f["opts"].index(o)]
        set_check(i, True)
        return o if js(f"{el(i)}.checked") else None
    text = spec.get("text")
    if text is None:
        return None
    if k == "date":
        return set_native(f["id"], text)
    v = set_text(f["id"], text)
    if spec.get("salary"):
        v = fix_salary_mask(f["id"], spec["salary"], v)
    return v


def upload_resume(fields, ctx):
    files = [f for f in fields if f["kind"] == "file"]
    good = [f for f in files if re.search(r"curric|resume|\bcv\b|anexar|attach|upload|arquivo|arraste|drop|documento", norm(f["label"]))
            and not re.search(r"laudo|cover|carta|foto|photo|picture|avatar|imagem", norm(f["label"]))]
    target = (good or files[:1])
    if not target:
        return None
    obj = cdp("Runtime.evaluate", expression=el(target[0]["id"]))["result"]["objectId"]
    files = P["resume_recruiting"] if ctx.get("track") == "recruiting" else P["resume"]
    cv = os.environ.get("AP_RESUME") or files[ctx["lang"]]
    cdp("DOM.setFileInputFiles", files=[cv], objectId=obj)
    time.sleep(6)
    print("CV attached:", os.path.basename(cv))
    return target[0]["id"]


def detect_ctx(args):
    t = js("document.body.innerText") or ""
    low = t.lower()
    pt = sum(low.count(w) for w in (" de ", " para ", "você", "vaga", " com ", "candidat"))
    en = sum(low.count(w) for w in (" the ", " and ", " you ", " with ", "apply", " your "))
    lang = args.get("lang") or ("pt" if pt > en else "en")
    contract = args.get("contract")
    if not contract:
        clt = re.search(r"\bclt\b|efetivo", low)
        pj = re.search(r"\bpj\b|pessoa jur[ií]dica|contractor|prestador", low)
        contract = "clt" if clt and not pj else ("pj" if pj else "")
    return {"lang": lang, "contract": contract, "currency": args.get("currency", ""), "track": args.get("track") or ""}


ADAPTERS = {"ats.rippling.com": "rippling", "pandape.infojobs": "pandape", "linkedin.com/jobs": "linkedin", "gupy.io": "gupy", "inhire.app": "inhire",
            "totvs.app": "totvs", "myworkdayjobs.com": "workday", "empregos.com.br": "empregos"}


def load_adapter():
    url = js("location.href") or ""
    for dom, name in ADAPTERS.items():
        if dom in url:
            exec(open(os.path.join(PIPE, "adapters", name + ".py"), encoding="utf-8").read(), globals())
            return name
    return None


def fill(args):
    js(DEEP)
    dismiss_cookies()
    ctx = detect_ctx(args)
    ctx["title"] = args.get("title")
    ad = load_adapter()
    if ad == "pandape":
        pd_run(args, ctx)
        return
    if ad == "linkedin":
        li_run(args, ctx)
        return
    if ad == "gupy":
        gp_run(args, ctx)
        return
    if ad == "inhire":
        (ih_questionnaire if "form-app.inhire.app" in js("location.href") else ih_run)(args, ctx)
        return
    generic_fill(args, ctx)


def generic_fill(args, ctx):
    """Answer every visible field from cache/rules; returns the list of fields still needing an answer."""
    cache = load_cache()
    done, review, last_detail, uploaded = set(), [], None, None
    for _pass in range(5):
        js(DEEP)
        fields = scan()
        ctx["labels"] = [norm(f["label"]) for f in fields]
        if uploaded is None:
            uploaded = upload_resume(fields, ctx) or ""
            if uploaded:
                review.append({"label": "resume", "kind": "file", "value": os.path.basename((P["resume_recruiting"] if ctx.get("track") == "recruiting" else P["resume"])[ctx["lang"]]), "source": "rule"})
                continue
        # invisible twins (opacity 0 + tabindex -1, e.g. InHire name=phoneCountry 'Brasil +55') belong to a widget: never type
        twins = set(js("window.__deep.all().filter(e => e.dataset && e.dataset.apid && e.tabIndex === -1 && getComputedStyle(e).opacity === '0').map(e => e.dataset.apid)") or [])
        new = [f for f in fields if f["id"] not in done and f["kind"] != "file" and f["id"] not in twins
               and not re.match(r"^(selecionar|select|selecione)\.*$", norm(f["label"]))]  # react-select hidden twins
        if not new:
            break
        for f in new:
            done.add(f["id"])
            filled_already = f["value"] not in ("", False, None, "Selecione", "Select", "Escolha uma opção") and f["kind"] not in ("checkbox",)
            if f["kind"] == "combo" and not f.get("opts"):
                f["opts"] = combo_opts(f)  # read the menu so rules can match bands/options
            spec = resolve(f, ctx, cache)
            if spec is None and re.search(r"especifi|specify|caso (tenha|sim)|if yes|se sim|se assinalou", norm(f["label"])) and f["kind"] in ("text", "textarea"):
                spec = {"text": last_detail or L(ctx, "Não se aplica.", "N/A."), "source": "rule"}
            if spec is None:
                review.append({"label": f["label"], "kind": f["kind"], "opts": (f.get("opts") or [])[:12], "req": f["req"],
                               "value": f["value"], "source": "UNKNOWN"})
                continue
            digits = lambda s: re.sub(r"\D", "", str(s or ""))
            same = (digits(f["value"]) and digits(f["value"]) == digits(spec.get("text"))) or norm(f["value"]) == norm(spec.get("text", ""))
            keep_contact = re.search(r"e-?mail|nome|name", norm(f["label"])) or (
                re.search(r"celular|telefone|phone", norm(f["label"])) and len(digits(f["value"])) >= 10)  # "+55" alone is not a phone
            if filled_already and f["kind"] in ("text", "email", "tel", "url", "textarea") and (same or keep_contact or "text" not in spec):
                v = f["value"]  # site pre-fill already right (or a contact field); wrong pre-fills get overwritten
            else:
                try:
                    v = apply_field(f, spec, ctx)
                except Exception as e:  # keep going; the review shows the failure
                    v = None
                    spec = dict(spec, error=str(e)[:120])
            if f["kind"] == "radio":
                last_detail = spec.get("detail") if v else None
            review.append({"label": f["label"], "kind": f["kind"], "value": v, "req": f["req"],
                           "source": spec.get("source") if v not in (None, "") else "FAILED", "opts": (f.get("opts") or [])[:12]
                           if v in (None, "") else None})
    os.makedirs(PIPE + r"\review", exist_ok=True)
    job = args.get("job") or ("page-" + AGENT if AGENT else "page")
    json.dump({"job": job, "url": js("location.href"), "ctx": {k: ctx[k] for k in ("lang", "contract")}, "fields": review},
              open(PIPE + rf"\review\{job}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    unknown = [r for r in review if r["source"] in ("UNKNOWN", "FAILED")]
    print(f"ctx={ctx['lang']}/{ctx['contract'] or '-'} fields={len(review)} filled={len(review) - len(unknown)} need_answer={len(unknown)}")
    for r in unknown:
        print(f"  [{r['source']}] {'*' if r.get('req') else ' '} {r['kind']}: {r['label'][:90]} | opts={r.get('opts')}")
    print(f"review: {PIPE}\\review\\{job}.json")
    return unknown


SUBMIT_TEXTS = ["submit", "enviar", "send", "apply", "candidatar", "candidate-se", "concluir", "finalizar", "submit application",
                "send application", "send information", "enviar candidatura", "enviar a minha candidatura", "enviar minha candidatura",
                "concluir candidatura", "finalizar candidatura", "confirmar candidatura"]
SUBMIT_RE = r"^(" + "|".join(re.escape(t) for t in sorted(SUBMIT_TEXTS, key=len, reverse=True)) + ")"


def is_submit_text(t):
    """Offline-testable twin of the JS test in submit(): first line of the button text starts with a final-button word."""
    return bool(re.search(SUBMIT_RE, ((t or "").strip().split(chr(10))[0]).strip(), flags=re.I))


OK_RE = r"candidatura enviada|inscri[cç][aã]o enviada|recebemos a sua inscri|application (was )?(sent|submitted)|inscri[cç][aã]o feita com sucesso|enviad[oa] com sucesso|received|thank|obrigad|recebid|submitted|success|inscri[cç][aã]o (feita|realizada|conclu)|candidatura (enviada|realizada|conclu)|finalize sua candidatura|confirmar sua candidatura|candidatura finalizada|candidatou com sucesso|candidatura realizada|successfully applied"


def li_submit(args):
    """LinkedIn: click 'Enviar candidatura' INSIDE the Easy Apply dialog, then require LinkedIn's own sent message."""
    nb = li_btn(LI_SEND)
    if not js(f"!!({nb})"):
        print("NO 'Enviar candidatura' in the dialog (not on the review page?)")
        return
    js(f"({nb}).scrollIntoView({{block:'center',behavior:'instant'}})")
    time.sleep(0.5)
    x, y = js(f"(() => {{ const r = ({nb}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(6)
    t = js("document.body.innerText") or ""
    m = re.search(r"candidatura (foi )?enviada|application (was )?sent|your application was sent", t, flags=re.I)
    if m:
        conf = t[m.start(): m.start() + 60].replace("\n", " ")
        print("CONFIRMED: " + conf)
        log_row(args, conf)
        press_key("Escape")  # close the post-apply dialog
    else:
        print("NOT CONFIRMED; check the page")


def submit(args):
    js(DEEP)
    dismiss_cookies()  # Factorial's banner covered the submit button (2026-11-18)
    if load_adapter() == "linkedin":
        return li_submit(args)
    b = f"""window.__deep.all().filter(e => /^(BUTTON|A|INPUT)$/.test(e.tagName) && e.getBoundingClientRect().height > 0 &&
      new RegExp({json.dumps(SUBMIT_RE)}, 'i').test(((e.textContent || e.value || e.getAttribute('aria-label') || '') + '').trim().split(String.fromCharCode(10))[0].trim()))"""
    n = js(f"({b}).length")
    if not n:
        print("NO SUBMIT BUTTON")
        return
    js(f"({b}).pop().scrollIntoView({{block:'center',behavior:'instant'}})")
    time.sleep(0.5)
    pre = js("document.body.innerText") or ""  # success text already on the page (e.g. Lever's resume-upload "Success!") must not count
    pre_n, pre_url = len(re.findall(OK_RE, pre, flags=re.I)), js("location.href")
    xy = f"(() => {{ const r = ({b}).pop().getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()"
    x, y = js(xy)
    try:
        click_at_xy(x, y)
    except Exception:  # the page often navigates during the click (IPC timeout); the read below decides
        pass
    time.sleep(3)
    try:  # nothing happened (same url, same text)? the button was probably covered: retry once at its current center
        unchanged = js("location.href") == pre_url and (js("document.body.innerText") or "") == pre
    except Exception:  # mid-navigation = it worked
        unchanged = False
    if unchanged:
        dismiss_cookies()
        js(f"({b}).pop().scrollIntoView({{block:'center',behavior:'instant'}})")
        time.sleep(0.5)
        x, y = js(xy)
        covered = js(f"(() => {{ const b = ({b}).pop(); const t = document.elementFromPoint({x}, {y}); return !!t && !b.contains(t) && !t.contains(b); }})()")
        try:
            if covered:  # something still sits on top: JS click
                js(f"({b}).pop().click()")
            else:
                click_at_xy(x, y)
        except Exception:
            pass
        print("retried submit click (" + ("JS, covered" if covered else "real click_at_xy") + ")")
    m, t = None, ""
    for _ in range(6):  # slow redirects (Zimmer/Phenom ~15 s to /applythankyou): poll up to ~30 s
        time.sleep(5)
        try:
            t = js("document.body.innerText") or ""
        except Exception:  # page mid-navigation
            continue
        ms = list(re.finditer(OK_RE, t, flags=re.I))
        m = ms[-1] if ms and (len(ms) > pre_n or js("location.href") != pre_url) else None
        if m:
            break
    conf = t[max(0, m.start() - 60): m.start() + 140].replace(chr(10), " ") if m else ""
    print("CONFIRMED: " + conf if m else "NO CONFIRMATION TEXT; url=" + js("location.href"))
    if m:
        log_row(args, conf)


def log_row(args, conf):
    row = (f"| {datetime.date.today()} | {args.get('company', '?')}, {args.get('title', '?')}, {'LinkedIn ' if str(args.get('job', '')).isdigit() else ''}{args.get('job', '?')} | "
           f"auto-apply pipeline ({args.get('ats', 'generic')}) | {os.path.basename(args.get('resume') or '') or ('recruiting CV, current' if args.get('track') == 'recruiting' else 'main CV, current')} | "
           f"review: pipeline\\review\\{args.get('job')}.json | CONFIRMED '{conf.strip()[:120]}' |")
    if AGENT:  # concurrent agents: private log, merged into APPLICATIONS.md later
        os.makedirs(os.path.join(KIT, "data", "logs"), exist_ok=True)
        locks.append_line(os.path.join(KIT, "data", "logs", AGENT + ".md"), row)
        print("logged to data/logs/" + AGENT + ".md")
        return
    path = os.path.join(KIT, "data", "APPLICATIONS.md")
    with locks.file_lock(path):
        L_ = open(path, encoding="utf-8").read().split("\n")
        idx = max([i for i, l in enumerate(L_) if l.startswith("| 20") or l.startswith("|---")] or [len(L_) - 1])
        L_.insert(idx + 1, row)
        open(path, "w", encoding="utf-8").write("\n".join(L_))


def quick_meta(url):
    """ap.py quick, step 1: open the posting and print META:{company,title} (adapter page_meta() or the page title)."""
    goto_url(url)
    wait_for_load()
    time.sleep(3)
    name = load_adapter()
    pm = globals().get("page_meta") if name else None
    try:
        meta = pm() if pm else {"title": (js("document.title") or "").strip(), "company": ""}
    except Exception:
        meta = {"title": (js("document.title") or "").strip(), "company": ""}
    meta["adapter"] = name or ""
    print("META:" + json.dumps(meta, ensure_ascii=False))


def quick(args):
    """ap.py quick, step 2: adapter one-shot (quick_apply hook) -> verify -> log; else start + fill (prints the gaps)."""
    url = args["url"]
    if js("location.href") != url:
        goto_url(url)
        wait_for_load()
        time.sleep(3)
    name = load_adapter()
    fn = globals().get("quick_apply") if name else None
    if fn:
        r = fn(url)
        if r == "applied":
            args.setdefault("ats", name)
            args["job"] = args.get("job") or url
            log_row(args, "one-click apply, page now reads the applied state")
        print("RESULT:" + json.dumps({"status": r, "adapter": name, "company": args.get("company"), "title": args.get("title")}, ensure_ascii=False))
        return
    print("RESULT:" + json.dumps({"status": "needs_form", "adapter": name or "generic"}, ensure_ascii=False))
    args["job"] = args.get("job") or (re.findall(r"\d{5,}", url) or [str(abs(hash(url)) % 10**8)])[-1]
    start(args)
    fill(args)


def start(args):
    """Open the ATS posting, detect the contract type from its text, then run the adapter's entry flow."""
    goto_url(args["url"])
    wait_for_load()
    time.sleep(5)
    low = (js("document.body.innerText") or "").lower()
    clt = bool(re.search(r"\bclt\b|efetivo", low))
    pj = bool(re.search(r"\bpj\b|pessoa jur[ií]dica|contractor|prestador", low))
    print(f"contract hint: clt={clt} pj={pj}")
    name = load_adapter()
    if name == "pandape":
        print(pd_start(args["url"]))
    else:
        print(f"no adapter entry flow for {js('location.href')[:80]}; use fill on the form page")


BTN_JS = """(() => { window.__apn = window.__apn || 0;
  const dlg = window.__deep.all().filter(d => (d.getAttribute('role') === 'dialog' || d.tagName === 'DIALOG' || /artdeco-modal|easy-apply-modal/.test(String(d.className)))
    && d.getBoundingClientRect().height > 200 && d.querySelector('input, textarea, select, button')).pop();
  return window.__deep.all().filter(e => (!dlg || dlg.contains(e)) && /^(BUTTON|A)$/.test(e.tagName) || e.type === 'submit' || e.getAttribute('role') === 'button')
  .filter(e => e.getBoundingClientRect().height > 0 && ((e.textContent || e.value || '') + '').trim().length > 1 && ((e.textContent || e.value || '') + '').trim().length < 40)
  .map(e => { if (!e.dataset.apid) e.dataset.apid = 'ap' + (++window.__apn); return [e.dataset.apid, ((e.textContent || e.value || '') + '').trim().split(String.fromCharCode(10))[0]]; }); })()"""


def snap(args):
    """Compact view of the page for the LLM: fields (id kind label = value [opts]) and buttons. No screenshots."""
    js(DEEP)
    dismiss_cookies()
    print("URL", js("location.href")[:110])
    for f in scan():
        if f["kind"] == "file":
            continue
        v = f["value"]
        if f["kind"] == "password":  # never print secrets into the transcript (leaked once, DBC 2026-11-17)
            v = f"<{len(v or '')} chars>"
        v = (v[:40] + f"…({len(v)})") if isinstance(v, str) and len(v) > 40 else v
        o = f.get("opts") or []
        o = (" [" + " / ".join(x[:28] for x in o[:8]) + (" …" if len(o) > 8 else "") + "]") if o and f["kind"] != "select" or len(o) < 15 else f" [{len(o)} options]"
        if args.get("empty") and v not in ("", None, False, "Selecione", "Select") and f["kind"] != "radio":
            continue
        print(f"{f['id']} {f['kind']}{'*' if f['req'] else ''} {f['label'][:70]!r} = {v!r}{o if f.get('opts') else ''}")
    b = js(BTN_JS)
    print("BUTTONS " + " | ".join(f"{i}:{t[:24]}" for i, t in b[:40]))


def choose_ac(i, typed, opt):
    """Autocomplete inputs (DBC mat-autocomplete): select-all + Delete, type the search, click the exact option."""
    js(f"(() => {{ const e = {el(i)}; e.scrollIntoView({{block:'center',behavior:'instant'}}); e.focus(); if (e.select) e.select(); }})()")
    press_key("Delete")
    time.sleep(0.3)
    cdp("Input.insertText", text=typed)
    time.sleep(2)
    o = (f"[...document.querySelectorAll('[role=option], mat-option, li, .ng-option, .rbt-menu .dropdown-item')].filter(e => e.getBoundingClientRect().height > 0"
         f" && (e.textContent||'').trim() === {json.dumps(opt)})[0]")
    if not js(f"!!({o})"):
        return None
    x, y = js(f"(() => {{ const r = ({o}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(1.5)
    return js(f"(({el(i)}) || {{}}).value") or f"picked {opt} (input re-rendered: chip)"


def act(args):
    """Run an action list: [{"id":..., "type": text} | {"id":..., "choose": option text/regex} | {"id":..., "check": bool} |
    {"id":..., "click": true} | {"id":..., "upload": "pt"|"en"} | {"sleep": s}]. Prints a readback per action."""
    js(DEEP)
    scan()
    js(BTN_JS)
    fields = {f["id"]: f for f in scan()}
    for a in json.loads(open(args["plan"], encoding="utf-8").read()) if args.get("plan") else json.loads(args["json"]):
        try:
            if "sleep" in a:
                time.sleep(a["sleep"]); continue
            i = a["id"]
            f = fields.get(i) or {"id": i, "kind": js(f"(({el(i)}) || {{}}).type || 'button'"), "opts": [], "ids": [i]}
            if "secret_env" in a:  # value comes from an env var (keyring/CPF via ap.py); never printed
                set_text(i, os.environ.get(a["secret_env"], ""))
                r = "*** (" + str(len(js(f"({el(i)}).value") or "")) + " chars)"
            elif "type" in a:
                r = set_native(i, a["type"]) if f["kind"] == "date" else set_text(i, a["type"])
                if f["kind"] == "password":
                    r = "*** (" + str(len(str(r))) + " chars)"
            elif "date" in a:  # react-datepicker style inputs: type + Enter
                r = set_datepicker(i, a["date"])
            elif "ac" in a:  # autocomplete: clear, type a["ac"], click the visible option whose text == a["choose"]
                r = choose_ac(i, a["ac"], a["choose"])
            elif "choose" in a:
                prefs = [a["choose"] if a.get("regex") else re.escape(norm(a["choose"]))]
                r = choose_select(f, prefs) if f["kind"] == "select" else choose_radio(f, prefs) if f["kind"] == "radio" else choose_combo(f, prefs, a.get("typed") or a["choose"])
            elif "check" in a:
                set_check(i, a["check"])
                r = js(f"{el(i)}.checked")
            elif "upload" in a:
                obj = cdp("Runtime.evaluate", expression=el(i))["result"]["objectId"]
                cdp("DOM.setFileInputFiles", files=[P["resume"][a["upload"]]], objectId=obj); time.sleep(6); r = "uploaded"
            elif a.get("click"):
                click(i); time.sleep(a.get("wait", 2)); r = "clicked"
            else:
                r = "no-op"
            print(f"{i}: {str(r)[:60]!r}")
        except Exception as e:
            print(f"{a.get('id', a) if isinstance(a, dict) else a}: ERROR {str(e)[:100]}")  # never echo the action (it may hold text/secrets)
        js(DEEP)
        fields.update({f["id"]: f for f in scan()})


# ---- generic page helpers (were scratch scripts on 2026-11-17; now ap.py click/page/shot/tabs/opts/call) ----
def click_text(txt, wait=2.5):
    """Real click on the visible element whose own text is exactly txt: buttons/links first, then leaf nodes
    (option tiles on DBC/Jobbol, TOTVS section titles, 'Continuar' spans). Returns True if clicked."""
    sels = ["button, a, [role=button], po-button, mat-option", "*"]
    for sel in sels:
        leaf = " && e.children.length === 0" if sel == "*" else ""
        e = (f"[...document.querySelectorAll({json.dumps(sel)})].filter(e => e.getBoundingClientRect().height > 0{leaf}"
             f" && (e.textContent||'').trim() === {json.dumps(txt)}).pop()")
        if js(f"!!({e})"):
            js(f"({e}).scrollIntoView({{block:'center',behavior:'instant'}})")
            time.sleep(0.4)
            x, y = js(f"(() => {{ const r = ({e}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
            try:
                click_at_xy(x, y)
            except Exception:  # navigation during the click
                pass
            time.sleep(wait)
            return True
    return False


def page_text(start="", n=1500):
    """Visible page text from the first occurrence of `start` (blank lines dropped). Keeps context small."""
    t = js("document.body.innerText") or ""
    i = t.find(start) if start else 0
    t = t[max(i, 0):]
    return chr(10).join(l for l in t.split(chr(10)) if l.strip())[:n]


def visible_options():
    """Option texts of whatever dropdown/autocomplete is open now (mat-option, role=option, react-select...)."""
    return js(OPTS_JS)[:80]


def tabs():
    if "pin_tabs" in globals():
        return pin_tabs()
    return [(t["targetId"][:8], t["url"][:110]) for t in list_tabs() if not t["url"].startswith("chrome")]


def switch_to(url_part):
    if "pin_adopt" in globals():  # deliberate: pin a tab that is already open in our profile
        return pin_adopt(url_part)
    t = next((t for t in list_tabs() if url_part in t["url"]), None)
    if t:
        switch_tab(t["targetId"], activate=True)
        time.sleep(2)
    return bool(t)


def set_datepicker(i, v):
    """react-datepicker (Phenom/Zimmer): typed text is ignored and reverts on blur. Open the calendar, set the header's
    year and month <select>s (React needs the native value setter + change event), then click the day cell. v = MM/DD/YYYY."""
    mm, dd, yy = v.split("/")
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    hdr = "window.__deep.all().find(e => /react-datepicker__header/.test(String(e.className)) && e.getBoundingClientRect().height > 0)"
    press_key("Escape")  # a calendar left open by another field would swallow the click
    time.sleep(0.4)
    for _ in range(3):  # the input toggles the calendar: click until it is open
        click(i)
        time.sleep(0.8)
        if js(f"!!({hdr})"):
            break
    for want in (yy, months[int(mm) - 1]):
        ok = js(f"""(() => {{ const h = {hdr}; if (!h) return 'no calendar';
          const s = [...h.querySelectorAll('select')].find(s => [...s.options].some(o => o.text === {json.dumps(want)}));
          if (!s) return 'no option {want}';
          const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
          set.call(s, [...s.options].find(o => o.text === {json.dumps(want)}).value);
          s.dispatchEvent(new Event('change', {{bubbles: true}})); return 'ok'; }})()""")
        if ok != "ok":
            press_key("Escape")
            return ok
        time.sleep(0.5)
    day = (f"window.__deep.all().find(e => /react-datepicker__day--0{dd}( |$)/.test(String(e.className))"
           f" && !/outside-month/.test(String(e.className)) && e.getBoundingClientRect().height > 0)")
    if not js(f"!!({day})"):
        press_key("Escape")
        return "no day " + dd
    x, y = js(f"(() => {{ const r = ({day}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(0.8)
    return js(f"{el(i)}.value")

# ---- Gmail verification codes in CHROME (fallback; Firefox ffmail.py is the default). Candidate's address only. ----
GMAIL_ME = P["email"].lower()


def mailcode(sender, minutes=20):
    """Own tab -> Gmail u/1 -> verify the signed-in address -> search recent mail from `sender` -> open only the newest hit
    -> print the 4-8 digit code and/or the first confirm/verify link. Nothing else from the mailbox is printed."""
    import urllib.parse
    goto_url("https://mail.google.com/mail/u/1/#inbox")
    wait_for_load()
    ok = False
    for _ in range(20):
        time.sleep(1.5)
        try:
            href, title = js("location.href"), js("document.title") or ""
        except Exception:
            continue
        if "accounts.google.com" in href:
            print("MAIL: Gmail is not signed in at u/1 in this Chrome (Google login page); the user must sign in " + GMAIL_ME + "")
            return
        if "mail.google.com/mail/u/1" not in href and "mail.google.com/mail/u/" in href:
            goto_url("about:blank")  # never read anything from a different account
            print("MAIL: Chrome redirected /u/1 to another account: the candidate's Gmail is NOT signed in at u/1 in this Chrome; the user must sign it in. Nothing read.")
            return
        if GMAIL_ME in title.lower() and "mail.google.com/mail/u/1" in href:
            ok = True
            break
    if not ok:
        print("MAIL: could not confirm the signed-in address is " + GMAIL_ME + " (title=" + (js("document.title") or "")[:40] + "); aborting")
        return
    after = int(time.time()) - int(minutes) * 60
    goto_url("https://mail.google.com/mail/u/1/#search/" + urllib.parse.quote(f"from:{sender} after:{after}"))
    time.sleep(4)
    row = "document.querySelector('div[role=main] tr.zA')"
    for _ in range(8):
        if js(f"!!({row})"):
            break
        time.sleep(1.5)
    else:
        print(f"MAIL: no message from {sender!r} in the last {minutes} min")
        return
    x, y = js(f"(() => {{ const r = ({row}).getBoundingClientRect(); return [r.x + r.width * 0.5, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(3.5)
    NL = chr(10)
    body = ""
    for _ in range(6):
        body = js("""(() => { const m = [...document.querySelectorAll('div.a3s')].filter(e => e.getBoundingClientRect().height > 0).pop();
          if (!m) return ''; const links = [...m.querySelectorAll('a[href]')].map(a => a.href).join(String.fromCharCode(10));
          return m.innerText + '@@LINKS@@' + links; })()""") or ""
        if body:
            break
        time.sleep(1.5)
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
    link = next((l for l in links.split(NL) if re.search(r"verif|confirm|activat|validate|token|magic|signin|sign-in|code=", l, re.I)
                 and not re.search(r"unsubscribe|google\.com/(intl|mail)|privacy", l, re.I)), None)
    print("CODE: " + code if code else "CODE: none")
    print("LINK: " + link[:400] if link else "LINK: none")
    goto_url("about:blank")


# ---- cookie banners (2026-11-19): reject/decline only, never "accept all" ----
COOKIE_REJECT = (r"^(rejeitar( todos| tudo| cookies| todos os cookies| cookies opcionais)?|recusar( todos| tudo| cookies| todos os cookies)?|negar( todos)?|"
                 r"reject( all| everything| cookies| all cookies| non-essential( cookies)?)?|decline( all| cookies| all cookies| optional cookies)?|deny( all)?|"
                 r"only (strictly necessary|strictly|essential|necessary|required)( cookies)?|"
                 r"(apenas|somente|so) (os )?(cookies )?(necessarios|essenciais)( cookies)?|use only necessary cookies|"
                 r"rechazar( todo| todas| todas las cookies| cookies)?|(solo|solamente) (las )?(cookies )?(necesarias|esenciales)|continuar sin aceptar)$")
COOKIE_CONFIRM = r"^(confirm my choices|confirmar (minhas )?escolhas|confirmar (mis )?(preferencias|selecciones)|save (my )?(choices|preferences|settings)|salvar (minhas )?(preferencias|escolhas))$"
COOKIE_NEVER = r"accept|aceit|acept|allow all|permitir|concordo|agree"


def _cn(t):
    return re.sub(r"\s+", " ", norm(t or "")).strip(" .!")


def cookie_btn_pick(texts):
    """Index of the reject-type button in `texts` (reject first, then 'confirm my choices'); never an accept button. None if absent."""
    for rx in (COOKIE_REJECT, COOKIE_CONFIRM):
        for i, t in enumerate(texts):
            n = _cn(t)
            if n and not re.search(COOKIE_NEVER, n) and re.search(rx, n):
                return i
    return None


COOKIE_JS = """(() => { const out = [];
  [...document.querySelectorAll('button, a, [role=button], input[type=button], input[type=submit]')].forEach(e => {
    const r = e.getBoundingClientRect(); if (r.height < 5 || r.width < 5) return;
    const t = ((e.textContent || e.value || e.getAttribute('aria-label') || '') + '').trim().split(String.fromCharCode(10))[0].trim();
    if (!t || t.length > 40) return;
    let c = e, ok = false; for (let k = 0; k < 7 && c; k++, c = c.parentElement) { if (/cookie|consent|privacidade|privacy|lgpd|gdpr/i.test((c.id || '') + ' ' + String(c.className) + ' ' + (c.innerText || '').slice(0, 600))) { ok = true; break; } }
    if (ok) { e.setAttribute('data-apck', String(out.length)); out.push(t); } });
  return out; })()"""


def dismiss_cookies():
    """Real-click the reject / 'only necessary' button of a visible cookie banner (PT/EN/ES). 'Confirm my choices' only after
    unticking optional boxes in the same banner. Never clicks an accept button. Prints one line only when something was clicked."""
    try:
        texts = js(COOKIE_JS) or []
        i = cookie_btn_pick(texts)
        if i is None:
            return False
        sel = f"document.querySelector('[data-apck=\"{i}\"]')"
        if re.search(COOKIE_CONFIRM, _cn(texts[i])):  # untick optional categories (not the disabled/necessary ones)
            js(f"""(() => {{ let c = {sel}; for (let k = 0; k < 6 && c && !c.querySelector('input[type=checkbox]'); k++) c = c.parentElement;
              if (c) c.querySelectorAll('input[type=checkbox]:checked:not(:disabled)').forEach(b => b.click()); }})()""")
            time.sleep(0.5)
        x, y = js(f"(() => {{ const e = {sel}; e.scrollIntoView({{block:'center',behavior:'instant'}}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
        time.sleep(0.3)
        click_at_xy(x, y)
        time.sleep(1.2)
        print("cookies: clicked " + repr(texts[i]))
        return True
    except Exception:
        return False


# ---- file upload to any control (2026-11-19): SuccessFactors '+', Factorial input[name=cv], hidden inputs ----
UPLOAD_PATHS = dict(P["resume"])


def walk_file_inputs(node, out=None):
    """All <input type=file> nodes in a DOM.getDocument(depth=-1, pierce=True) tree (children, iframes, shadow roots)."""
    out = [] if out is None else out
    if not isinstance(node, dict):
        return out
    if str(node.get("nodeName", "")).upper() == "INPUT":
        at = node.get("attributes") or []
        d = dict(zip(at[::2], at[1::2]))
        if str(d.get("type", "")).lower() == "file":
            out.append({"backendNodeId": node.get("backendNodeId"), "name": d.get("name", ""), "id": d.get("id", ""), "attrs": d})
    for k in ("children", "shadowRoots"):
        for c in node.get(k) or []:
            walk_file_inputs(c, out)
    for k in ("contentDocument", "templateContent"):
        if node.get(k):
            walk_file_inputs(node[k], out)
    return out


def pick_file_input(inputs, label_rx):
    """Prefer an input whose name/id/class matches the label regex, else the first one."""
    try:
        rx = re.compile(label_rx, re.I)
    except re.error:
        rx = re.compile(re.escape(label_rx), re.I)
    for f in inputs:
        if rx.search(" ".join([f["name"], f["id"], str(f["attrs"].get("class", "")), str(f["attrs"].get("data-testid", ""))])):
            return f
    return inputs[0] if inputs else None


UPLOAD_CTL_JS = """((src) => { let test; try { const rx = new RegExp(src, 'i'); test = s => rx.test(s); } catch (e) { const l = src.toLowerCase(); test = s => s.toLowerCase().includes(l); }
  const txt = e => ((e.textContent || '') + ' ' + (e.getAttribute('aria-label') || '') + ' ' + (e.title || '') + ' ' + String(e.className) + ' ' + (e.name || '')).trim();
  const c = [...document.querySelectorAll('button, a, label, [role=button], span, div, i, input')].filter(e => { const r = e.getBoundingClientRect();
    return r.height > 4 && r.width > 4 && test(txt(e)) && (e.textContent || '').length < 120 && e.type !== 'hidden'; });
  const leaf = c.filter(e => !c.some(o => o !== e && e.contains(o)));
  const e = leaf[0]; if (!e) return null; e.scrollIntoView({block: 'center', behavior: 'instant'}); const r = e.getBoundingClientRect();
  return [r.x + r.width / 2, r.y + r.height / 2, e.tagName + ' ' + (e.textContent || '').trim().slice(0, 30)]; })"""


def upload_any(label_regex, path):
    """Click the upload control matching label_regex with the native file chooser intercepted, then set the file on the chooser's
    input; if no chooser event arrives, walk the whole DOM (pierce: iframes, shadow roots) for input[type=file]."""
    path = os.path.abspath(path)
    if not os.path.exists(path):
        return "NO FILE " + path
    cdp("Page.enable")
    cdp("DOM.enable")
    how, sent, ctl = "", False, None
    try:
        cdp("Page.setInterceptFileChooserDialog", enabled=True)
        drain_events()
        ctl = js(f"{UPLOAD_CTL_JS}({json.dumps(label_regex)})")
        if ctl:
            time.sleep(0.3)
            click_at_xy(ctl[0], ctl[1])
            time.sleep(3)
            fc = [e for e in drain_events() if e.get("method") == "Page.fileChooserOpened"]
            if fc and fc[0]["params"].get("backendNodeId"):
                cdp("DOM.setFileInputFiles", files=[path], backendNodeId=fc[0]["params"]["backendNodeId"])
                how, sent = "chooser (" + ctl[2] + ")", True
    finally:
        try:
            cdp("Page.setInterceptFileChooserDialog", enabled=False)
        except Exception:
            pass
    if not sent:
        root = cdp("DOM.getDocument", depth=-1, pierce=True)["root"]
        f = pick_file_input(walk_file_inputs(root), label_regex)
        if not f:
            return "NO file input found" + (" (clicked " + ctl[2] + ")" if ctl else " and no control matching " + repr(label_regex))
        cdp("DOM.setFileInputFiles", files=[path], backendNodeId=f["backendNodeId"])
        how = "DOM input name=" + f["name"]
    time.sleep(4)
    return "uploaded " + os.path.basename(path) + " via " + how


# ---- Himalayas job -> final ATS url (2026-11-19) ----
CLOSED_RX = r"no longer (available|accepting|open)|(job|position|listing|role) (is |has been |was )?(closed|expired|filled|removed)|this job (has )?expired|expired job|not accepting applications|no longer active|page not found"


def closed_listing(text):
    # Himalayas shows a "Job expired?" report link on every open posting (2026-11-22 false CLOSED)
    text = re.sub(r"job expired\?", " ", text or "", flags=re.I)
    return bool(re.search(CLOSED_RX, text, flags=re.I))


def resolve_himalayas(url):
    """Open a himalayas.app job, real-click 'Apply now', read the "I'm ready to apply" link (himalayas.app/apply/<code>), follow it
    and return the final ATS url (or 'CLOSED')."""
    goto_url(url)
    wait_for_load()
    time.sleep(5)
    t = js("document.body.innerText") or ""
    e = "[...document.querySelectorAll('button, a')].filter(e => /^apply now$/i.test((e.textContent||'').trim()) && e.getBoundingClientRect().height > 0)[0]"
    if not js(f"!!({e})"):
        return "CLOSED" if closed_listing(t) else "NO 'Apply now' button; url=" + js("location.href")[:100]
    if closed_listing(t[:1500]):
        return "CLOSED"
    js(f"({e}).scrollIntoView({{block:'center',behavior:'instant'}})")
    time.sleep(0.4)
    x, y = js(f"(() => {{ const r = ({e}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    href = None
    for _ in range(8):
        time.sleep(1.2)
        href = js("(([...document.querySelectorAll('a')].find(a => /ready to apply/i.test(a.textContent || '') && a.href)) || {}).href")
        if href:
            break
    if not href:
        # 2026-11-22: "I'm ready to apply" became a <button> that opens the ATS in a NEW tab
        b = "[...document.querySelectorAll('button')].find(b => /ready to apply/i.test(b.textContent || '') && b.getBoundingClientRect().height > 0)"
        if js(f"!!({b})"):
            before = {t["targetId"] for t in list_tabs()}
            x, y = js(f"(() => {{ const r = ({b}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
            click_at_xy(x, y)
            for _ in range(10):
                time.sleep(1.2)
                new = [t for t in list_tabs() if t["targetId"] not in before]
                if new:
                    switch_tab(new[0]["targetId"], activate=True)
                    wait_for_load()
                    time.sleep(3)
                    return js("location.href")
            if "himalayas.app" not in (js("location.href") or ""):
                return js("location.href")
    if not href:
        return "CLOSED" if closed_listing(js("document.body.innerText") or "") else "NO 'I'm ready to apply' link; url=" + js("location.href")[:100]
    goto_url(href)
    wait_for_load()
    time.sleep(5)
    final = js("location.href")
    if "himalayas.app/apply" in final:  # redirect still pending
        time.sleep(5)
        final = js("location.href")
    return final
