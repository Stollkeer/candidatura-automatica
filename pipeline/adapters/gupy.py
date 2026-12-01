# Gupy (*.gupy.io). Learned on PagBank, 2026-11-16.
# Login: e-mail + password (keyring entry named in config/profile.json) on /candidates/signin is the reliable path;
# passwordless SMS/e-mail codes often do not arrive. Gupy keeps NO CV file: the structured profile is what the company
# sees (editing it changes every active application), so per-job tailoring goes in 'Apresente-se!'.
# Screening (research 2026-11-22, summary in docs/ATS_NOTES.md): the ONLY automatic rejection is a company question
# marked 'Pergunta eliminatória' (wrong answer = instant rejection, answers can't be edited). On such a question answer
# only from facts in apply_answers.md; if the fact is unknown, stop and mark the job blocked for the user. The AI ranking
# reads only the profile's Experiência and Habilidades (up to 30 skills), so 'Apresente-se!' is for the human reader.
# Login: the candidate signs in to Gupy HIMSELF/HERSELF (LinkedIn or Google button). Automated LinkedIn SSO was unreliable. LinkedIn may
# re-ask its password ("Olá novamente"): typed from AP_LI_PW (Credential Manager 'autoapply-linkedin'), then "Permitir".
# If the automated path is used: LinkedIn login e-mail = profile 'login_email'.
# Steps (one URL, /candidates/applications/<id>/steps/<id>/curriculum): "Continuar" -> referral/employee radios +
# source -> "Salvar e continuar" -> company questions ("Responder agora"; docs like RG/mother/father/birthplace come
# from AP_DOCS) -> "Salvar e continuar" opens a dialog "Perguntas opcionais não respondidas" -> "Enviar assim mesmo"
# -> optional "Apresente-se!" (presentation <= 1.500 chars, written per job by Opus, + up to 3 skills) ->
# "Finalizar candidatura" -> "Candidatura finalizada!".
# Traps: Gupy's cookie banner has "Rejeitar Todos"; a news banner ("Não, obrigado") sits at the bottom; signup/signin
# pages raise beforeunload dialogs (cdp Page.handleJavaScriptDialog).
ADAPTER = "gupy"
DOCS = json.loads(os.environ.get("AP_DOCS") or "{}")


def gp_click_text(rx, wait=2.0):
    b = f"""[...document.querySelectorAll('button, a')].find(e => e.getBoundingClientRect().height > 0 && new RegExp({json.dumps(rx)}, 'i').test((e.innerText||'').trim()))"""
    if not js(f"!!({b})"):
        return False
    js(f"({b}).scrollIntoView({{block:'center'}})")
    time.sleep(0.4)
    x, y = js(f"(() => {{ const r = ({b}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    try:
        click_at_xy(x, y)
    except Exception:
        pass
    time.sleep(wait)
    return True


def gp_dialog():
    try:
        cdp("Page.handleJavaScriptDialog", accept=True)
    except Exception:
        pass


def gp_login():
    """From a Gupy signin page: LinkedIn SSO into the existing account."""
    gp_dialog()
    gp_click_text(r"^Rejeitar Todos$", 1.5)
    if not gp_click_text(r"^LinkedIn$", 8):
        return "no LinkedIn button"
    gp_dialog()
    if "linkedin.com/uas/login" in js("location.href") or "checkpoint" in js("location.href"):
        pw = "document.querySelector('#password, input[type=password]')"
        em = "document.querySelector('#username, input[name=session_key]')"
        if js(f"!!{em} && {em}.getBoundingClientRect().height > 0") and not js(f"{em}.value"):
            js(f"{em}.focus()")
            cdp("Input.insertText", text=P.get("login_email") or P["email"])
        js(f"{pw}.focus()")
        cdp("Input.insertText", text=os.environ.get("AP_LI_PW", ""))
        press_key("Enter")
        time.sleep(9)
    if "linkedin.com/oauth" in js("location.href"):
        gp_click_text(r"^(Permitir|Allow)$", 10)
    gp_dialog()
    return "login -> " + js("location.href")[:90]


DOC_RULES = [(r"^\W*\d*\.?\s*rg\b|identidade|registro geral", "rg"), (r"orgao (emissor|expedidor)|emissor|expedidor", "rg_issuer"),
             (r"nome da mae|mother", "mother"), (r"nome do pai|father", "father"),
             (r"naturalidade|cidade.*nascimento|birthplace|place of birth", "birthplace")]


def gp_questions(ctx):
    """Company questions: map each textarea to its numbered question; docs from AP_DOCS, the rest via rules/cache."""
    qs = js("""(() => { const out = []; for (const t of [...document.querySelectorAll('textarea, input[type=text]')].filter(e => e.getBoundingClientRect().height > 0)) {
        let c = t.parentElement, q = '';
        for (let k = 0; k < 6 && c && !q; k++, c = c.parentElement) { const ls = (c.innerText||'').split(String.fromCharCode(10)).map(s => s.trim()).filter(s => /^\\d+\\./.test(s)); if (ls.length === 1) q = ls[0]; }
        if (!t.dataset.apid) t.dataset.apid = 'ap' + (++window.__apn);
        out.push([t.dataset.apid, q, t.value]); } return out; })()""")
    cache = load_cache()
    log, unknown = [], []
    for i, q, v in qs:
        nq = norm(q)
        # document fields are short labels; long compliance questions ("... Órgão Público ...") must not match
        key = next((k for rx, k in DOC_RULES if re.search(rx, nq)), None) if len(nq) < 80 else None
        if key and DOCS.get(key):
            set_text(i, DOCS[key])
            log.append(f"{q[:40]} -> {key}")
            continue
        spec = resolve({"label": q, "kind": "textarea", "opts": []}, ctx, cache)
        if spec and spec.get("text"):
            val = ("R$ " + f"{int(spec['text']):,}".replace(",", ".")) if spec.get("salary") else spec["text"]
            set_text(i, val)
            log.append(f"{q[:40]} -> {val[:30]}")
        elif not v and "*" in q:
            unknown.append(q)
    return log, unknown


def gp_run(args, ctx):
    url = js("location.href")
    if "/signin" in url or "/signup" in url:
        print("  " + gp_login())
    gp_click_text(r"^(Não, obrigado|No, thanks)$", 1)
    for _ in range(8):
        gp_dialog()
        txt = js("document.body.innerText")
        if "Candidatura finalizada" in txt or "Application Completed" in txt:
            print("  DONE: Candidatura finalizada!")
            return
        if gp_click_text(r"^(Continuar|Continue)$", 5):
            continue
        # the answered questions stay in the DOM under the "Apresente-se" panel: detect the panel by its buttons
        if ("Apresente-se" in txt or "Introduce yourself" in txt) and ("Personalizar candidatura" in txt or "Personalize application" in txt or js("!!document.querySelector('textarea')")):
            print("  PERSONALIZE: write the presentation (<= 1.500 chars) + pick 3 skills with act, then submit (Finalizar candidatura).")
            return
        clicked = gp_click_text(r"^(Responder agora|Answer now)$", 4)
        if clicked or ("Perguntas criadas" in js("document.body.innerText") or "Questions created by" in js("document.body.innerText")):
            log, unknown = gp_questions(ctx)
            for line in log:
                print("  Q " + line)
            left = [u for u in generic_fill(args, ctx) if u.get("req") or u["kind"] == "radio"]  # radios/checkboxes on the page
            left = [u for u in left if not re.match(r"^max\.? ?\d", norm(u["label"]))]  # textareas handled by gp_questions
            if unknown or left:
                print("  NEEDS ANSWER: " + " | ".join(unknown + [u["label"][:80] for u in left]))
                return
        elif generic_fill(args, ctx):
            print("  NEEDS ANSWER (see list above)")
            return
        if gp_click_text(r"^(Salvar e continuar|Save and continue)$", 4):
            gp_click_text(r"^(Enviar assim mesmo|Submit anyway|Send anyway)$", 6)
            continue
        if js("[...document.querySelectorAll('button')].some(b => /Finalizar candidatura|Finish application/.test(b.innerText))"):
            print("  READY: optional personalization skipped or done; submit clicks 'Finalizar candidatura'.")
            return
        print("  no known next step; snap to inspect")
        return
