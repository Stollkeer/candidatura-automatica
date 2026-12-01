# InHire (*.inhire.app). Learned on Conta Azul, Semantix, BRQ (2026-11-16).
# Page 1 ("1. Informações"): generic rules fill name/CPF/email/phone/LinkedIn/salary/radios and the resume.
# Location: "País de origem" and "Cidade" are dropdowns with their own "Pesquisar" search box inside the menu: open the
# field, type in "Pesquisar", click the exact option ("Brasil (BR)", "Rio de Janeiro - RJ"). Country is often preset.
# Phone: a text twin shows "Brasil +55"; the real tel input starts as "+55" (must be typed, not kept).
# Page 2 ("2. Diversidade") then the questionnaire in a cross-origin iframe (form-app.inhire.app): Typeform-like,
# single-choice questions auto-advance (never click OK after a choice), text questions need OK. Ends with
# "Inscrição feita com sucesso".
ADAPTER = "inhire"


def ih_pick(field_label_rx, option, search):
    f = next((x for x in scan() if re.search(field_label_rx, norm(x["label"]))), None)
    if not f:
        return "no field " + field_label_rx
    if norm(f["value"]) == norm(option) or option in js("document.body.innerText"):
        return "already " + option
    click(f["id"])
    s = "window.__deep.all().find(e => e.tagName === 'INPUT' && /pesquisar|search/i.test(e.placeholder||'') && e.getBoundingClientRect().height > 0)"
    if js(f"!!({s})"):
        x, y = js(f"(() => {{ const r = ({s}).getBoundingClientRect(); return [r.x + 40, r.y + r.height / 2]; }})()")
        click_at_xy(x, y)
        time.sleep(0.4)
    cdp("Input.insertText", text=search)
    time.sleep(2)
    o = f"window.__deep.all().filter(e => e.getBoundingClientRect().height > 0 && e.children.length < 3 && (e.textContent||'').trim() === {json.dumps(option)}).pop()"
    if not js(f"!!({o})"):
        press_key("Escape")
        return "no option " + option
    x, y = js(f"(() => {{ const r = ({o}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(1.5)
    return "picked " + option


IH_VIEW = """[...document.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.top > 0 && r.bottom < innerHeight && e.children.length === 0 && (e.textContent||'').trim(); })"""


def ih_q_current():
    items = js(f"{IH_VIEW}.map(e => [e.tagName, (e.textContent||'').trim()])")
    q, opts = "", []
    for i, (tag, txt) in enumerate(items):
        if tag == "SPAN" and re.fullmatch(r"\d+", txt) and i + 1 < len(items):
            q = items[i + 1][1]
            opts = [t for g, t in items[i + 2:] if g == "SPAN" and not re.search(r"conclu|^\d+$", t)]
            break
    inp = js("[...document.querySelectorAll('input:not([type=hidden]), textarea')].filter(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.top > 0 && r.bottom < innerHeight; }).length")
    return q, opts, bool(inp)


def ih_click_text(txt, tag="SPAN"):
    # buttons wrap their label in a child (Winnin 'Iniciar'), so they are matched by tag, not among leaf nodes
    view = IH_VIEW if tag != "BUTTON" else "[...document.querySelectorAll('button')].filter(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.top > 0 && r.bottom < innerHeight; })"
    e = f"{view}.find(e => e.tagName === {json.dumps(tag)} && (e.textContent||'').trim() === {json.dumps(txt)})"
    if not js(f"!!({e})"):
        return False
    x, y = js(f"(() => {{ const r = ({e}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(1.8)
    return True


def ih_multi(texts):
    """Answer the current question with one or more options. Clicks the first; if the question auto-advanced it was
    single-choice and we stop; otherwise (multi-select) clicks the rest, then OK. Returns what happened."""
    q0 = ih_q_current()[0]
    if not ih_click_text(texts[0]):
        return "no option " + texts[0][:40]
    if ih_q_current()[0] != q0:
        return "single-choice: " + texts[0][:40]
    for t in texts[1:]:
        if not ih_click_text(t):
            return "no option " + t[:40]
    if js(f"{IH_VIEW}.some(e => /^Enviar$/.test((e.textContent||'').trim()))"):
        return "READY: last question answered (%d options); submit clicks 'Enviar'" % len(texts)
    ih_click_text("OK", "P") or ih_click_text("OK", "BUTTON")
    time.sleep(1.5)
    return "multi: %d options + OK -> next: %s" % (len(texts), ih_q_current()[0][:60])


def ih_questionnaire(args, ctx):
    """Run on the form-app.inhire.app page (open the iframe src in its own ACTIVE tab). Stops before 'Enviar'."""
    cache = load_cache()
    ih_click_text("Iniciar", "BUTTON")  # never press Enter here: on these forms Enter = OK (skips a question)
    time.sleep(2)
    last = None
    for _ in range(30):
        q, opts, has_input = ih_q_current()
        if not q:
            print("  no question in view (finished or loading); snap to inspect")
            return
        if q == last:
            print(f"  STUCK on: {q[:90]}")
            return
        f = {"label": q, "kind": "radio" if opts and not has_input else "textarea", "opts": opts}
        spec = resolve(f, ctx, cache)
        if spec is None or spec.get("unknown"):
            print(f"  NEEDS ANSWER: {q[:120]} | opts={opts[:8]}")
            return
        if f["kind"] == "radio":
            prefs = spec.get("choose") or [re.escape(norm(spec.get("text", "")))]
            # cached 'choose' answers are literal option texts: normalize them like pick() normalizes the options
            o = (pick(opts, prefs) or pick(opts, ["^" + re.escape(norm(p)) + "$" for p in prefs])
                 or pick(opts, ["^" + re.escape(norm(p)) for p in prefs]))  # option text continues after the cached label
            if not o:
                print(f"  NO MATCH: {q[:90]} | opts={opts[:8]} | prefs={prefs}")
                return
            ih_click_text(o)
            v = o
        else:
            i = "[...document.querySelectorAll('input:not([type=hidden]), textarea')].find(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.top > 0 && r.bottom < innerHeight; })"
            js(f"({i}).focus()")
            v = str(spec.get("text", ""))
            if spec.get("salary"):
                v = str(spec["salary"])
            cdp("Input.insertText", text=v)
            time.sleep(0.6)
        print(f"  Q: {q[:80]} -> {v[:50]}")
        last = q
        enviar = js(f"{IH_VIEW}.some(e => /^Enviar$/.test((e.textContent||'').trim()))")
        if enviar:
            print("  READY: last question answered; submit clicks 'Enviar'.")
            return
        if f["kind"] != "radio" or js(f"{IH_VIEW}.some(e => e.tagName === 'P' && (e.textContent||'').trim() === 'OK')") and ih_q_current()[0] == q:
            ih_click_text("OK", "P") or press_key("Enter")


# ---- 2026-11-19 cleanup: everything done by hand on Contabilizei / Winnin is code now ----
# Entry points: ih_full(args) = page 1 -> page 2 -> questionnaire tab -> list of questions.  ih_run = page 1 only (fill).
IH_DD = "[...document.querySelectorAll('.react-dropdown-select')]"
IH_DIVERSITY = [  # (question regex, wanted option regex)
    (r"identidade de g[eê]nero|gender identity", r"^prefiro n[aã]o|prefer not"),
    (r"orienta[cç][aã]o sexual|sexual orientation", r"^prefiro n[aã]o|prefer not"),
    (r"cor ou ra[cç]a|\braça\b|\brace\b", r"^prefiro n[aã]o|prefer not"),
    (r"pessoa com defici[eê]ncia|\bpcd\b|disabilit", r"^n[aã]o$|^no$"),
]
IH_RADIO_NAMES = {"workmodel": (r"remot",), "contracttype": (r"clt|efetiv",)}  # fallback by input name when no rule answers
IH_CONSENT_RX = r"privacidade|privacy|consent|li e (concordo|aceito)|termos|lgpd"
IH_NEXT_RX = r"^(avan[cç]ar|pr[oó]ximo|continuar|next|enviar|concluir|finalizar)"


def ih_opt_match(options, rx):
    """First option (aria-label or text) matching rx, case/accent-insensitive. Offline-testable."""
    return next((o for o in options if re.search(rx, norm(o))), None)


def ih_dd_expr(rx):
    """JS expression for the react-dropdown-select that belongs to a field: its own text/placeholder, or a small wrapper's text
    (<= 150 chars, up to 3 levels up, so one field's label never matches its neighbour). rx is a JS regex source (case-insensitive)."""
    return (f"{IH_DD}.find(d => {{ const R = new RegExp({json.dumps(rx)}, 'i'); if (R.test((d.innerText||'') + ' ' + (d.getAttribute('placeholder')||'') + ' ' + (d.getAttribute('aria-label')||''))) return true;"
            f" let c = d.parentElement; for (let k = 0; k < 3 && c; k++, c = c.parentElement) {{ const t = c.innerText || ''; if (t.length < 150 && R.test(t)) return true; }} return false; }})")


def ih_real_click(expr, dx=None):
    xy = js(f"(() => {{ const e = ({expr}); if (!e) return null; e.scrollIntoView({{block:'center'}}); const r = e.getBoundingClientRect();"
            f" return [r.x + {('Math.min(r.width / 2, ' + str(dx) + ')') if dx else 'r.width / 2'}, r.y + r.height / 2]; }})()")
    if not xy:
        return False
    time.sleep(0.4)
    xy = js(f"(() => {{ const r = ({expr}).getBoundingClientRect(); return [r.x + {('Math.min(r.width / 2, ' + str(dx) + ')') if dx else 'r.width / 2'}, r.y + r.height / 2]; }})()")
    click_at_xy(xy[0], xy[1])
    time.sleep(1.0)
    return True


def ih_dd_pick(dd, option_rx, search=""):
    """Open a react-dropdown-select with a REAL click, type `search` in its own search input, real-click the [role=option] whose
    aria-label matches option_rx (JS regex source). dd = JS expression for the dropdown."""
    if not js(f"!!({dd})"):
        return "no dropdown"
    js(f"({dd}).scrollIntoView({{block:'center'}})")
    time.sleep(0.4)
    if js(f"({dd}).getAttribute('aria-expanded')") != "true":
        ih_real_click(dd, 60)
        time.sleep(0.8)
    si = f"({dd}).querySelector('input:not([name=phoneCountry]):not([type=hidden])')"  # its own search box ('Pesquisar')
    if search and js(f"!!({si})"):
        js(f"({si}).focus()")
        cdp("Input.insertText", text=search)
        time.sleep(1.8)
    opt = (f"[...({dd}).querySelectorAll('[role=option]')].find(o => new RegExp({json.dumps(option_rx)}, 'i').test(o.getAttribute('aria-label') || o.textContent))")
    if not js(f"!!({opt})"):
        seen = js(f"[...({dd}).querySelectorAll('[role=option]')].slice(0, 5).map(o => o.getAttribute('aria-label') || o.textContent.trim()).join(' | ')")
        press_key("Escape")
        return "no option; first: " + str(seen)[:120]
    ih_real_click(opt)
    time.sleep(0.8)
    return "picked"


def ih_set_language(want=r"portugu"):
    """The page language switch must be Portuguese [BR] before filling: labels are matched in Portuguese."""
    sel = js("""(() => { const s = [...document.querySelectorAll('select')].find(s => [...s.options].some(o => /portugu/i.test(o.text)));
      if (!s) return null; return /portugu/i.test(s.options[s.selectedIndex].text) ? 'already' : 'select'; })()""")
    if sel == "already":
        return "language: already Portuguese"
    if sel == "select":
        js("""(() => { const s = [...document.querySelectorAll('select')].find(s => [...s.options].some(o => /portugu/i.test(o.text)));
          const o = [...s.options].find(o => /portugu.*br|portugu/i.test(o.text)); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
          set.call(s, o.value); s.dispatchEvent(new Event('change', {bubbles: true})); })()""")
        time.sleep(2.5)
        return "language: switched (select)"
    dd = ih_dd_expr(r"english|portugu[eê]s|espa[nñ]ol|idioma|language")  # react-dropdown language switch
    if js(f"!!({dd})"):
        if re.search("portugu", js(f"({dd}).innerText") or "", flags=re.I):
            return "language: already Portuguese"
        r = ih_dd_pick(dd, r"portugu.s.*br|portugu", "")
        time.sleep(2.5)
        return "language: " + r
    return "language: no switch found"


def ih_phone_country():
    """Pick 'Brasil +55' in the flag dropdown BEFORE typing the number (the tel input forces its country prefix)."""
    dd = f"{IH_DD}.find(d => d.querySelector('input[name=phoneCountry]'))"
    if not js(f"!!({dd})"):
        return "phone: no country dropdown"
    if re.search(r"\+55|brasil", js(f"({dd}).innerText + ' ' + (({dd}).querySelector('input[name=phoneCountry]').value || '')") or "", flags=re.I):
        return "phone: already Brasil +55"
    return "phone: " + ih_dd_pick(dd, r"brasil|brazil|\+55", "Bras")


def ih_location():
    out = []
    pais = ih_dd_expr(r"selecione o pa[ií]s|pa[ií]s de origem|^pa[ií]s|country")
    if js(f"!!({pais})") and not re.search(r"brasil", js(f"({pais}).innerText") or "", flags=re.I):
        out.append("pais: " + ih_dd_pick(pais, r"^brasil", "Bras"))  # buttons [role=option] aria-label 'Brasil (BR)'
        time.sleep(1.2)
    cid = ih_dd_expr(r"cidade|city")
    if js(f"!!({cid})") and not re.search(r"rio de janeiro", js(f"({cid}).innerText") or "", flags=re.I):
        out.append("cidade: " + ih_dd_pick(cid, r"rio de janeiro - rj", "Rio de Janeiro"))
    return "; ".join(out) or "location: already set"


def ih_radio_real(i):
    """Select a radio by a REAL click on the input inside its label (label/JS clicks did not register on InHire)."""
    xy = js(f"""(() => {{ const e = {el(i)}; if (!e) return null; e.scrollIntoView({{block:'center'}}); let t = e.getBoundingClientRect().height > 0 ? e : (e.closest('label') || e.parentElement);
      const r = t.getBoundingClientRect(); return [r.x + Math.min(r.width / 2, 12), r.y + r.height / 2]; }})()""")
    if not xy:
        return False
    time.sleep(0.3)
    click_at_xy(xy[0], xy[1])
    time.sleep(0.8)
    return bool(js(f"(({el(i)}) || {{}}).checked"))


def ih_radios(ctx):
    """Unchecked radio groups (workModel, contractType, yes/no questions): answer by rules/cache, else by input-name fallback; real clicks."""
    cache = load_cache()
    js(DEEP)
    done = []
    for f in [x for x in scan() if x["kind"] == "radio"]:
        if f.get("value") not in (None, "", False):
            continue
        spec = resolve(f, ctx, cache)
        prefs = (spec or {}).get("choose") or ([re.escape(norm(spec["text"]))] if spec and spec.get("text") else None)
        if (not prefs or spec.get("unknown")):
            nm = (js(f"(({el(f['ids'][0])}) || {{}}).name") or "").lower()
            prefs = IH_RADIO_NAMES.get(nm)
            if nm == "contracttype" and ctx.get("contract") == "pj":
                prefs = (r"pj|pessoa jur",)
        o = pick(f["opts"], list(prefs)) if prefs else None
        if not o:
            continue
        i = f["ids"][f["opts"].index(o)]
        done.append(f"{f['label'][:30]}={o[:20]}:{'ok' if ih_radio_real(i) else 'FAILED'}")
    return "radios: " + (", ".join(done) or "none to set")


def ih_page1(args, ctx):
    js(DEEP)
    out = [ih_set_language()]
    js(DEEP)
    out.append(ih_phone_country())  # before the number is typed
    out.append("location " + ih_location())
    js(DEEP)
    generic_fill(args, ctx)  # name, CPF, e-mail, phone number, LinkedIn, salary, resume, radios by rules
    js(DEEP)
    out.append(ih_radios(ctx))
    for o in out:
        print("  " + o)


def ih_run(args, ctx):
    ih_page1(args, ctx)
    print("  NEXT: snap to review, then `call --expr \"ih_full({})\"` continues (or click 'Avançar').")


def ih_click_next():
    """Real-click the visible primary button of the form page (Avançar/Próximo/Enviar...)."""
    js(DEEP)
    bs = js("""[...document.querySelectorAll('button')].filter(b => b.getBoundingClientRect().height > 0 && !b.disabled).map((b, i) => { b.setAttribute('data-apn', i); return (b.textContent || '').trim(); })""") or []
    for i, t in enumerate(bs):
        if re.search(IH_NEXT_RX, norm(t)):
            ih_real_click(f"document.querySelector('[data-apn=\"{i}\"]')")
            time.sleep(2.5)
            return t
    return None


def ih_page2(ctx):
    """'2. Diversidade': gender / orientation / race -> 'Prefiro não responder', PCD -> 'Não', privacy consent."""
    js(DEEP)
    out = []
    for q, want in IH_DIVERSITY:
        dd = ih_dd_expr(q)
        if not js(f"!!({dd})"):
            continue
        out.append(q.split("|")[0][:14] + ": " + ih_dd_pick(dd, want.replace("^", "^\\s*"), ""))
    js(DEEP)
    for f in scan():
        if f["kind"] == "checkbox" and re.search(IH_CONSENT_RX, norm(f["label"])) and not re.search(r"n[aã]o concordo|nao concordo", norm(f["label"])) and not f["value"]:
            set_check(f["id"], True)
            out.append("consent: ticked")
    return "page2: " + ("; ".join(out) or "nothing found")


def ih_iframe_src():
    return js("[...document.querySelectorAll('iframe')].map(f => f.src).find(s => (s || '').includes('form-app.inhire.app'))")


IH_ALL_Q = """(() => { const items = [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && (e.textContent || '').trim()).map(e => [e.tagName, (e.textContent || '').trim()]);
  const qs = []; for (let i = 0; i < items.length - 1; i++) { const [tag, t] = items[i]; if (tag === 'SPAN' && /^\\d+$/.test(t)) { const q = {n: +t, q: items[i + 1][1], opts: []};
    for (let j = i + 2; j < items.length && !(items[j][0] === 'SPAN' && /^\\d+$/.test(items[j][1])); j++) if (items[j][0] === 'SPAN' && !/conclu|^OK$/i.test(items[j][1])) q.opts.push(items[j][1]); qs.push(q); } }
  return qs; })()"""


def ih_list_questions():
    """On the form-app.inhire.app tab: press 'Iniciar' (never Enter), then list every question the DOM exposes (text + options) so the
    caller can write answers; free text is never answered here."""
    ih_click_text("Iniciar", "BUTTON")
    time.sleep(2)
    qs = js(IH_ALL_Q) or []
    if not qs:
        q, opts, has_input = ih_q_current()
        qs = [{"n": 1, "q": q, "opts": opts}] if q else []
    return qs


def ih_full(args=None):
    """Page 1 -> page 2 -> questionnaire iframe in a new ACTIVE tab -> prints and returns the questions (nothing answered)."""
    args = args or {}
    ctx = detect_ctx(args)
    ctx["title"] = args.get("title")
    if "form-app.inhire.app" not in (js("location.href") or ""):
        ih_page1(args, ctx)
        if not ih_iframe_src():
            print("  next:", ih_click_next())  # page 1 -> page 2 (or straight to the questionnaire on Winnin-style forms)
            time.sleep(2)
            if not ih_iframe_src():
                print("  " + ih_page2(ctx))
                print("  next:", ih_click_next())
                time.sleep(3)
        src = ih_iframe_src()
        if not src:
            print("  NO questionnaire iframe (form-app.inhire.app) on the page: snap, or the application ended at page 2")
            return []
        t = new_tab(src)
        switch_tab(t, activate=True)  # background tabs freeze the form
        time.sleep(6)
    qs = ih_list_questions()
    print(f"QUESTIONNAIRE {len(qs)} question(s); answer with act/ih_multi or cache + `fill` on this tab; free text is yours to write:")
    for q in qs:
        print(f"  {q['n']}. {q['q'][:130]} | opts={[o[:40] for o in q['opts'][:8]]}")
    return qs
