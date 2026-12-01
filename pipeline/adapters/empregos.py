# empregos.com.br (job board, ASP.NET WebForms + a Nuxt front). Search/scrape side lives in feeds/poll.py
# (fetch_empregos, empregos_cards, empregos_detail).
#
# ACCOUNT: the candidate's e-mail; password in the keyring (entry named in config/profile.json). The password fields
# cap at 15 chars and silently truncate. If signed out: candidato.empregos.com.br/login.aspx, act ap1 = e-mail,
# ap2 = {"secret": <keyring entry>}, click "Entrar". Lost password: the "Esqueceu sua senha?" modal
# (__doPostBack lkbAbrirModalEsqueciSenha) e-mails AUTO-LOGIN links (www.empregos.com.br/la.aspx?hash=...); opening one
# signs in with no password (ap.py mail links --match "la\.aspx").
#
# APPLY: on /vaga/<id>/<slug>, signed in, the "Candidatar-se" button applies in ONE CLICK with the stored profile. There
# is no review step, no CV upload, no letter field, no questions. The button then reads "Candidatura enviada" (that is
# the confirmation; reload the job page to read it). Signed out, the same button opens a new tab
# /formulario-curriculo?vagaTitulo=...&vg=<id> (sign-up form; "E-mail já cadastrado" means: sign in instead).
# => The PROFILE is the CV. Fix the profile BEFORE clicking. Tracking application status is Premium-only (paid): don't.
#
# PROFILE (candidato.empregos.com.br/meu-curriculo.aspx), every section opens with a __doPostBack link; click by id:
#   ucCandidatoEdicao1_lkbEditarObjetivosProfissionais   cargos 1-3 (autocomplete: act {"ac": text, "choose": exact}),
#                                                        Mínimo aceitável / Pretensão (digits only)
#   ucCandidatoEdicao1_lkbEditarResumoCurriculo          textarea, max 1500 chars
#   ucCandidatoEdicao1_lkbEditarExperiecnias (sic)       then rptExperienciasProfissionaisExibicao_ctlNN_lkbEditarExperiencia
#   ucCandidatoEdicao1_lkbAdicionarExperiencia           new job: Nome da empresa (max 50), Ramo (select), Cargo (max 50),
#                                                        *Salário final REQUIRED, admissão/saída dd/mm/aaaa,
#                                                        Emprego atual, descrição max 1500
#   ucCandidatoEdicao1_lkbEditarEscolaridade / lkbAdicionarEscolaridade   grau (select: "Mestrado cursando",
#                                                        "Superior completo"...), área (select), instituição, datas
#   ucCandidatoEdicao1_txtInputHabilidades + lkbAdicionarHabilidades   one skill per click; WAIT ~4 s between adds
#                                                        or every other one is lost (postback race)
#   Save = the visible link with text "Salvar". After each save the page posts back: re-snap (ids change).
# Traps: the city/role inputs are autocompletes ("Cidade não encontrada" if typed only); the sign-up form pre-ticks the
# e-mail marketing box (untick: optional marketing stays off); "Adicionar curso" sits next to the skills "Adicionar"
# (match the button by id, never by text).
ADAPTER = "empregos"
EMP_PREFIX = "ctl00_ctl00_ContentBody_ContentBody_ucCandidatoEdicao1_"


def emp_sent_count():
    """'currículos enviados' counter on the candidate page (the only reliable proof of an application: the job page's
    button can read 'Candidatar-se' again on a later visit even when the application went through, 2026-11-22)."""
    goto_url("https://candidatos.empregos.com.br/minha-pagina")
    for _ in range(15):
        time.sleep(1)
        t = js("document.body.innerText") or ""
        m = re.search(r"(\d+)\s*curr[ií]culos enviados", t)
        if m:
            return int(m.group(1))
    return None


def emp_state():
    """'signed_out' | 'applied' (button reads 'Candidatura enviada') | 'open' for the current /vaga/ page.
    Waits up to 15 s for the Nuxt front to render the signed-in header."""
    t = ""
    for _ in range(15):
        t = js("document.body.innerText") or ""
        if "Olá," in t or "Entrar" in t[:600]:
            break
        time.sleep(1)
    if "Olá," not in t:
        return "signed_out"
    return "applied" if "Candidatura enviada" in t else "open"


def emp_apply(url):
    """Counter before -> open job -> one click -> counter after. Returns 'applied' (counter +1), 'already' (button says
    so), 'no_change' (click accepted but the counter did not move: probably applied before), or 'signed_out'.
    Call it only after a duplicate check (ap.py quick does that)."""
    n0 = emp_sent_count()
    goto_url(url)
    time.sleep(2)
    s = emp_state()
    if s != "open":
        return "already" if s == "applied" else s
    if not click_text("Candidatar-se"):
        return "no_button"
    time.sleep(5)
    n1 = emp_sent_count()
    if n0 is not None and n1 is not None:
        return "applied" if n1 > n0 else "no_change"
    return "unverified"


def emp_section(link_id):
    """Open a profile section editor by the suffix of its __doPostBack link id (see the table above)."""
    js(f"document.getElementById('{EMP_PREFIX}{link_id}').click()")
    time.sleep(4)


def emp_save():
    js("""(() => { const b = [...document.querySelectorAll('a,button,input[type=submit]')]
        .filter(x => /^salvar$/i.test((x.innerText || x.value || '').trim()) && x.offsetHeight); b[0].click(); })()""")
    time.sleep(4)


def emp_add_skills(skills):
    emp_section("lkbEditarHabilidades")
    for s in skills:
        js(f"(() => {{ const i = document.getElementById('{EMP_PREFIX}txtInputHabilidades'); i.focus(); i.value = ''; }})()")
        cdp("Input.insertText", text=s)
        time.sleep(0.5)
        js(f"document.getElementById('{EMP_PREFIX}lkbAdicionarHabilidades').click()")
        time.sleep(4)


# ---- fast-path hooks used by engine.quick (ap.py quick / batch) ----
def page_meta():
    m = json.loads(js(r"""JSON.stringify({title: (document.querySelector('h1')?.innerText || '').trim(),
        company: ([...document.querySelectorAll('a[href*="/empresa/"]')].map(a => a.innerText.trim()).filter(Boolean)[0] || ''),
        doc: document.title})"""))
    if not m["company"]:  # page title: "<emoji> <Title> na <Company> - <City>, <UF> | Empregos.com.br"
        mm = re.search(r" na (.+?) - [^|]+\|", m["doc"])
        m["company"] = mm.group(1).strip() if mm else ""
    m.pop("doc", None)
    return m


def quick_apply(url):
    return emp_apply(url)
