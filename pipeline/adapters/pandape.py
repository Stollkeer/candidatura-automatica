# Pandapé (InfoJobs ATS, *.pandape.infojobs.com.br). Learned on SFERA, 2026-11-16.
# Flow: /Detail/<id> -> /ApplyCT/<id> (email) -> "Incluir um novo currículo" -> /Apply profile form (collapsible
# sections, resume import fills it badly) -> "SEGUINTE" -> one screening question per page -> "Concluir Candidatura"
# -> confirmation e-mail the USER must click.
# Traps: date masks drop the last digit if a key is pressed after typing; experiences need Área + Especialização +
# Nível + Estado/Cidade; salary max must be > min; language chips cannot be edited (delete + re-add); the resume
# import splits skills into fragments; the InfoJobs-account consent is optional (leave unticked).
ADAPTER = "pandape"
PD_AREA = [("Informática, TI, Telecomunicações", "ERP / CRM / Sistemas Integrados", "Consultor"),
           ("Logística", "Estoque, Armazenagem, Depósito", "Analista"),
           ("Recursos Humanos", "Recrutamento e Seleção", "Consultor"),
           ("Recursos Humanos", "Recrutamento e Seleção", "Analista"),
           ("Administração", "Administração Geral", "Assistente"),
           ("Administração", "Administração Geral", "Estagiário")]
PD_LANGS = [("Português", "Nativo"), ("Inglês", "Avançado"), ("Espanhol", "Intermediário"), ("Alemão", "Intermediário")]
PD_SKILLS = ["Automação de processos", "Inteligência Artificial", "Python", "SQL", "LLM", "Playwright", "ETL", "ERP",
             "Supply Chain", "Gestão de estoque", "Integração de sistemas", "Varejo"]


def N(name):
    return f"document.getElementsByName({json.dumps(name)})[0]"


def pd_type(name, v, nudge=False, esc=True):
    js(f"(() => {{ const e = {N(name)}; e.scrollIntoView({{block:'center'}}); e.focus(); e.select && e.select(); }})()")
    time.sleep(0.25)
    press_key("Delete")
    cdp("Input.insertText", text=v)
    time.sleep(0.35)
    if nudge:  # makes character counters update; never on masked (date) fields
        press_key(" ")
        press_key("Backspace")
    elif esc:  # closes date pickers; autocomplete inputs clear on Escape, so they pass esc=False
        press_key("Escape")
    js(f"(() => {{ const e = {N(name)}; e.dispatchEvent(new Event('change', {{bubbles:true}})); e.blur(); }})()")
    time.sleep(0.3)
    return js(f"{N(name)}.value")


def pd_sel(name, text=None, value=None, wait=1.0):
    if text is not None:
        value = js(f"(() => {{ const o = [...{N(name)}.options].find(o => o.text.trim() === {json.dumps(text)}); return o ? o.value : null; }})()")
        if value is None:
            return "NO OPTION " + text
    js(f"""(() => {{ const s = {N(name)}; s.value = {json.dumps(str(value))}; s.dispatchEvent(new Event('change', {{bubbles:true}}));
        if (window.jQuery) jQuery(s).trigger('change'); }})()""")
    time.sleep(wait)
    return js(f"(() => {{ const s = {N(name)}; return s.options[s.selectedIndex] ? s.options[s.selectedIndex].text : ''; }})()")


def pd_click(expr):
    js(f"({expr}).scrollIntoView({{block:'center'}})")
    time.sleep(0.4)
    x, y = js(f"(() => {{ const r = ({expr}).getBoundingClientRect(); return [r.x + Math.min(r.width / 2, 12), r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(0.9)


def pd_check(name, want=True, value=None):
    e = (f"[...document.getElementsByName({json.dumps(name)})].find(r => r.value === {json.dumps(value)})" if value else N(name))
    if bool(js(f"({e}).checked")) != want:
        lab = f"(({e}).closest('label') || document.querySelector('label[for=\"' + ({e}).id + '\"]') || ({e}))"
        pd_click(lab)
    return js(f"({e}).checked")


def pd_button(text_re):
    return f"""[...document.querySelectorAll('a, button')].find(e => e.getBoundingClientRect().height > 0 && new RegExp({json.dumps(text_re)}, 'i').test((e.textContent||'').trim()))"""


def pd_show(expr, header):
    """Open the collapsible section `header` when the element `expr` is not visible."""
    if js(f"!!({expr}) && ({expr}).getBoundingClientRect().height > 0"):
        return True
    h = f"""[...document.querySelectorAll('*')].filter(e => e.getBoundingClientRect().height > 0 && e.children.length < 2 && (e.textContent||'').trim().startsWith({json.dumps(header)})).pop()"""
    if js(f"!!({h})"):
        pd_click(h)
        time.sleep(1.0)
    return js(f"!!({expr}) && ({expr}).getBoundingClientRect().height > 0")


def pd_open_sections():
    heads = js("""[...document.querySelectorAll('*')].filter(e => e.getBoundingClientRect().height > 0 && e.children.length < 2 &&
      /^(Perfil profissional|Experiência Profissional|Formação Acadêmica|Cursos e Certificações|Idiomas|Competências|Pretensão salarial|Informações complementares|Diversidade)/.test((e.textContent||'').trim()))
      .map(e => (e.textContent||'').trim())""")
    for h in dict.fromkeys(heads):
        body_open = js(f"""(() => {{ const h = [...document.querySelectorAll('*')].filter(e => e.getBoundingClientRect().height > 0 && e.children.length < 2 && (e.textContent||'').trim() === {json.dumps(h)}).pop();
          const sec = h.closest('section, .card, .panel, .accordion-item') || h.parentElement.parentElement;
          return [...sec.querySelectorAll('input, textarea, select, button, a')].filter(x => x.getBoundingClientRect().height > 0).length > 0; }})()""")
        if not body_open:
            pd_click(f"""[...document.querySelectorAll('*')].filter(e => e.getBoundingClientRect().height > 0 && e.children.length < 2 && (e.textContent||'').trim() === {json.dumps(h)}).pop()""")


def pd_index(kind):
    return js(f"[...document.querySelectorAll('input[name=\"{kind}.index\"]')].map(e => e.value)")


def pd_delete_block(kind, k):
    """Click the 'Excluir' button inside the block that holds this index's fields."""
    btn = f"""(() => {{ let a = document.getElementsByName('{kind}[{k}].IdPortal')[0] || document.querySelector('[name^="{kind}[{k}]."]');
      while (a && ![...a.querySelectorAll('a, button')].some(b => (b.textContent||'').trim() === 'Excluir')) a = a.parentElement;
      return a ? [...a.querySelectorAll('a, button')].find(b => (b.textContent||'').trim() === 'Excluir') : null; }})()"""
    if js(f"!!{btn}"):
        pd_click(btn)
        time.sleep(1.0)
        ok = """[...document.querySelectorAll('.modal.show button, .modal.in button, .swal2-confirm, [role=dialog] button')]
          .find(b => b.getBoundingClientRect().height > 0 && /^(sim|ok|confirmar|excluir|yes)$/i.test((b.textContent||'').trim()))"""
        if js(f"!!({ok})"):
            pd_click(ok)
            time.sleep(1.0)


def pd_experiences(ctx):
    exps = P["exp"]["pt"]
    pd_show(pd_button(r"Incluir Experi"), "Experiência Profissional")
    ids = pd_index("Experiences")
    while len(ids) < len(exps):
        pd_click(pd_button(r"Incluir Experi"))
        time.sleep(1.5)
        ids = pd_index("Experiences")
    out = []
    for k, ex, (area, spec, lvl) in zip(ids, exps, PD_AREA):
        p = f"Experiences[{k}]."
        pd_type(p + "Job", ex["cargo"], esc=False)  # autocomplete inputs: Escape clears them
        pd_type(p + "Company", ex["empresa"], esc=False)
        pd_sel(p + "IdCategory1", text=area, wait=1.5)
        pd_sel(p + "IdCategory2", text=spec)
        pd_sel(p + "IdManagerialLevel", text=lvl)
        pd_sel(p + "IdLocation2", value="182", wait=2.5)
        pd_sel(p + "IdLocation3", text="Rio de Janeiro - RJ")
        pd_type(p + "BeginDate", ex["inicio"])
        if ex["fim"] is None:
            pd_check(p + "CurrentlyWorking", True)
        else:
            pd_check(p + "CurrentlyWorking", False)
            pd_type(p + "EndDate", ex["fim"])
        d = pd_type(p + "Description", ex["desc"], nudge=True)
        out.append(f"{ex['empresa'][:22]}:{len(d)}")
    for k in ids[len(exps):]:  # only blocks beyond our 6 entries (parser leftovers)
        pd_delete_block("Experiences", k)
    blank = [k for k in pd_index("Experiences") if not js(f"{N('Experiences[' + k + '].Job')}.value")]
    if blank:
        out.append(f"WARNING {len(blank)} experiences with empty Cargo")
    extra = len(pd_index("Experiences")) - len(exps)
    return "experiences " + ", ".join(out) + (f"  (WARNING: {extra} extra parsed entries; delete in review)" if extra > 0 else "")


def pd_studies(ctx):
    # from config/profile.json "education": (course, institution, Studying|Finished, start, end, city); the first entry
    # is matched when the parsed course looks like a master's/postgrad, the last one otherwise.
    plan = [(d["course_pt"], d["institution"], "Studying" if d["status"] == "in_progress" else "Finished", d["start"],
             d.get("end") or "", d.get("city", "")) for d in P["education"]] or [("", "", "Finished", "", "", "")]
    pd_show(pd_button(r"Incluir Forma"), "Formação Acadêmica")
    ids = pd_index("Studies")
    out = []
    for k in ids:
        p = f"Studies[{k}]."
        course = norm(js(f"{N(p + 'Study')}.value"))
        row = plan[0] if re.search(r"mestrado|master|pos|mba|doutor", course) else plan[-1]
        pd_check(p + "StudyStatus", True, value=row[2])
        pd_type(p + "BeginDate", row[3])
        if js(f"!!{N(p + 'EndDate')} && {N(p + 'EndDate')}.getBoundingClientRect().height > 0"):
            pd_type(p + "EndDate", row[4])
        pd_sel(p + "IdLocation2", value="182", wait=2.5)
        pd_sel(p + "IdLocation3", text=row[5])
        out.append(row[1][-5:-1])
    return "studies " + ",".join(out) + ("" if len(ids) >= 2 else "  (WARNING: fewer than 2 studies; add in review)")


def pd_languages(ctx):
    pd_show(pd_button(r"Incluir idioma"), "Idiomas")
    for _ in range(10):
        x = """[...document.querySelectorAll('span.chip-inner')].filter(e => e.getBoundingClientRect().height > 0 && e.textContent.includes(','))[0]"""
        if not js(f"!!({x})"):
            break
        pd_click(f"({x}).querySelector('i')")
    vs = lambda kind: f"""[...document.querySelectorAll('select')].filter(s => s.getBoundingClientRect().height > 0 && /{kind}$/.test(s.name))[0]"""
    for n, (lang, lvl) in enumerate(PD_LANGS):
        if not js(f"!!({vs('IdLanguage')})"):
            pd_click(pd_button(r"Incluir idioma"))
        for kind, t in (("IdLanguage", lang), ("IdLanguageLevel", lvl)):
            js(f"""(() => {{ const s = {vs(kind)}; const o = [...s.options].find(o => o.text.trim() === {json.dumps(t)}); s.value = o.value;
              s.dispatchEvent(new Event('change', {{bubbles:true}})); if (window.jQuery) jQuery(s).trigger('change'); }})()""")
        near = f"""(() => {{ const sy = ({vs('IdLanguageLevel')}).getBoundingClientRect().top; const bs = [...document.querySelectorAll('a, button')]
          .filter(e => e.getBoundingClientRect().height > 0 && (e.textContent||'').trim() === 'Incluir');
          bs.sort((a, b) => Math.abs(a.getBoundingClientRect().top - sy) - Math.abs(b.getBoundingClientRect().top - sy)); return bs[0]; }})()"""
        pd_click(near)
    return "languages " + str(js("""[...document.querySelectorAll('span.chip-inner')].filter(e => e.getBoundingClientRect().height > 0 && e.textContent.includes(',')).length"""))


def pd_skills(ctx):
    pd_show("document.getElementById('SearchSkills')", "Competências")
    for _ in range(40):
        x = """[...document.querySelectorAll('span.chip-inner')].filter(e => e.getBoundingClientRect().height > 0 && !e.textContent.includes(','))[0]"""
        if not js(f"!!({x})"):
            break
        pd_click(f"({x}).querySelector('i')")
    inp = "document.getElementById('SearchSkills')"
    if not pd_show(inp, "Competências"):
        return "skills: no search box"
    for sk in PD_SKILLS:
        pd_click(inp)
        js(f"{inp}.select()")
        cdp("Input.insertText", text=sk)
        time.sleep(1.2)
        near = f"""(() => {{ const sy = {inp}.getBoundingClientRect().top; const bs = [...document.querySelectorAll('a, button')]
          .filter(e => e.getBoundingClientRect().height > 0 && (e.textContent||'').trim() === 'Incluir');
          bs.sort((a, b) => Math.abs(a.getBoundingClientRect().top - sy) - Math.abs(b.getBoundingClientRect().top - sy)); return bs[0]; }})()"""
        pd_click(near)
    return "skills " + str(js("""[...document.querySelectorAll('span.chip-inner')].filter(e => e.getBoundingClientRect().height > 0 && !e.textContent.includes(',')).length"""))


def pd_personal(ctx):
    out = []
    for name, v in (("Name", P["first"]), ("Surname", P["last"]), ("BirthDate", P["birth"]), ("Phone", P["phone_digits"]),
                    ("Phone2", P["phone_digits"]), ("AddressNumber", P["number"]), ("AddressComplement", P["complement"])):
        if js(f"!!{N(name)}"):
            out.append(pd_type(name, v)[:12])
    if P["cpf"] and js(f"!!{N('CPF')}"):
        pd_type("CPF", P["cpf"])
    if js(f"!!{N('CEP')}") and not js(f"{N('CEP')}.value"):
        pd_type("CEP", P["cep"])
    pd_show(N("Summary"), "Perfil profissional")
    if js(f"!!{N('Summary')}"):
        out.append(str(len(pd_type("Summary", P["about"]["pt"], nudge=True))))
    for name, v in (("Job", P["title"]["pt"]), ("PreferredJob", ctx.get("title") or "Especialista em IA")):
        if pd_show(N(name), "Perfil profissional"):
            out.append(pd_type(name, v, esc=False)[:14])
    return "personal " + " ".join(out)


def pd_salary(ctx):
    pd_show(N("SalaryMin"), "Pretensão salarial")
    amt = P["salary"]["clt"] if ctx.get("contract") == "clt" else P["salary"]["pj"]
    a = pd_type("SalaryMin", str(amt))
    b = pd_type("SalaryMax", str(amt + 500))
    h = pd_sel("IdWorkingHour", text="Período Integral")
    c = pd_sel("IdContractWorkType", text="Efetivo – CLT" if ctx.get("contract") == "clt" else "Prestador de Serviços (PJ)")
    return f"salary {a}-{b} {h} {c}"


def pd_form(args, ctx):
    """Profile page (/Apply): fix everything the resume import got wrong, tick the job consent, stop before SEGUINTE."""
    log = []
    for step in (pd_personal, pd_experiences, pd_studies, pd_languages, pd_skills, pd_salary):
        try:
            log.append(step(ctx))
        except Exception as e:
            log.append(f"{step.__name__} ERROR {str(e)[:100]}")
    log.append("terms " + str(pd_check("HasAcceptedTerms", True)))
    return log


def pd_question_label():
    return js("""(() => { const t = document.body.innerText; const i = t.indexOf('Pergunta '); const s = t.slice(i).split(String.fromCharCode(10)).map(x => x.trim()).filter(Boolean); return s[1] || ''; })()""")


def pd_question(args, ctx, cache):
    """One screening question page: answer from cache/rules; returns (label, answer or None)."""
    js(DEEP)
    fields = [f for f in scan() if f["kind"] in ("radio", "textarea", "text", "select", "checkgroup")]
    if not fields:
        return None, None
    f = fields[0]
    f["label"] = js("""(() => { const t = document.body.innerText; const i = t.indexOf('Pergunta '); const s = t.slice(i).split(String.fromCharCode(10)).map(x => x.trim()).filter(Boolean); return s[1] || ''; })()""")
    ctx["labels"] = [norm(f["label"])]
    spec = resolve(f, ctx, cache)
    if spec is None and re.search(r"se assinalou|especifique|caso tenha|quem indicou", norm(f["label"])):
        spec = {"text": "Não se aplica."}
    if spec is None or spec.get("unknown"):
        return f["label"], None
    return f["label"], apply_field(f, spec, ctx)


def pd_questions(args, ctx):
    cache = load_cache()
    answered = []
    for _ in range(40):
        if js(f"!!({pd_button(r'^Concluir Candidatura')})") and not js(f"!!({pd_button(r'^Próxima pergunta')})"):
            lab, v = pd_question(args, ctx, cache)
            answered.append((lab, v))
            break
        lab, v = pd_question(args, ctx, cache)
        answered.append((lab, v))
        if v in (None, ""):
            break
        pd_click(pd_button(r"^Próxima pergunta"))
        time.sleep(2.5)
        if pd_question_label() == lab:
            answered.append((lab, "STUCK: page did not advance"))
            break
    return answered


def pd_errors():
    return js("""[...document.querySelectorAll('.field-validation-error, .text-danger, .invalid-feedback, .error')]
      .filter(e => e.getBoundingClientRect().height > 0 && e.textContent.trim()).map(e => e.textContent.trim().slice(0, 90))""")


def pd_run(args, ctx):
    """Whole Pandapé flow from the profile page to the last question; stops before 'Concluir Candidatura'."""
    if not js("document.body.innerText.includes('Pergunta ')"):
        for line in pd_form(args, ctx):
            print("  " + line)
        pd_click(pd_button(r"^SEGUINTE$"))
        time.sleep(6)
        errs = pd_errors()
        if errs:
            print("  FORM ERRORS: " + " | ".join(dict.fromkeys(errs)))
            return
    for lab, v in pd_questions(args, ctx):
        print(f"  Q: {(lab or '')[:90]} -> {str(v)[:60] if v not in (None, '') else 'NEEDS ANSWER'}")
    if js(f"!!({pd_button(r'^Concluir Candidatura')})"):
        print("  READY: last question answered; review, then submit clicks 'Concluir Candidatura' (user must confirm by e-mail).")


def pd_start(url):
    """Entry flow: Detail URL -> /ApplyCT/<id> -> e-mail -> new resume -> resume import. Lands on the profile form."""
    m = re.search(r"https://[^/]+", url)
    vid = re.search(r"/(?:Detail|ApplyCT)/(\d+)", url)
    if not (m and vid):
        return "pd_start: cannot parse " + url
    goto_url(f"{m.group(0)}/ApplyCT/{vid.group(1)}")
    wait_for_load()
    time.sleep(5)
    ok = """[...document.querySelectorAll('button')].find(b => b.getBoundingClientRect().height > 0 && /^Aceitar$/.test((b.textContent||'').trim()))"""
    if js(f"!!({ok})"):  # cookie banner without a reject option blocks the page
        pd_click(ok)
    pd_type("Email", P["email"], esc=False) if js(f"!!{N('Email')}") else None
    if not js(f"!!{N('Email')}"):
        e = "[...document.querySelectorAll('input[type=email], input')].find(i => i.getBoundingClientRect().height > 0)"
        pd_click(e)
        cdp("Input.insertText", text=P["email"])
    pd_click(pd_button(r"^CONTINUAR$"))
    time.sleep(5)
    if js("document.body.innerText.includes('Encontramos o seu currículo')"):
        pd_click("""[...document.querySelectorAll('label, div, span')].filter(e => e.getBoundingClientRect().height > 0 && e.children.length < 3 && (e.textContent||'').trim() === 'Incluir um novo currículo').pop()""")
        pd_click(pd_button(r"^CONTINUAR$"))
        time.sleep(6)
    js(DEEP)
    f = js("""window.__deep.all().filter(e => e.type === 'file').map((e, i) => i)""")
    if f:
        obj = cdp("Runtime.evaluate", expression="window.__deep.all().filter(e => e.type === 'file')[1] || window.__deep.all().filter(e => e.type === 'file')[0]")["result"]["objectId"]
        cdp("DOM.setFileInputFiles", files=[P["resume"]["pt"]], objectId=obj)
        time.sleep(14)
    return "pd_start: " + js("location.href")[:90]
