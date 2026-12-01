# Workday (*.myworkdayjobs.com). Learned on Iberdrola/Neoenergia R-33253, 2026-11-17.
# Account: "Criar conta" with the candidate e-mail + generated password (keyring 'autoapply-site-<tenant>.wdN.myworkdayjobs.com'),
# then a "Confirmar conta de candidato" e-mail (link valid 24 h; Gmail = mail/u/1, never u/0).
# Step 1 "Preencher automaticamente com base no currículo": setFileInputFiles on input[type=file], "Continuar".
# Step 2 "Minhas informações": "Como você ficou sabendo" is a PROMPT (type "LinkedIn" + Enter, click the option);
#   Prefixo/Estado are button[aria-haspopup=listbox] (wd_select). Field ids go stale after every re-render: never
#   reuse apN ids across calls; address fields by group + label (these helpers).
# Step 3 "Minha experiência": the resume parser swaps titles/companies and invents entries -> wd_experiences()
#   rewrites every "Experiência profissional N" block from experiences_pt.py / exp_texts.json and deletes extras.
ADAPTER = "workday"

WD_SEC = """((name) => { const h = [...document.querySelectorAll('h3,h4,h5,legend,div,span')].find(e => e.children.length === 0 && (e.textContent||'').trim() === name && e.getBoundingClientRect().height > 0);
  if (!h) return null; let c = h.parentElement;
  while (c && !(c.querySelectorAll('input,textarea').length && [...c.querySelectorAll('h3,h4,h5,legend,div,span')].filter(e => e.children.length === 0 && /^(Experiência profissional|Formação|Idiomas|Work Experience|Education|Languages) \\d+$/.test((e.textContent||'').trim())).length <= 1)) c = c.parentElement;
  return c; })"""


def _sec(name):
    return f"{WD_SEC}({json.dumps(name)})"


def _field(name, label):
    return f"""(() => {{ const c = {_sec(name)}; if (!c) return null;
      return [...c.querySelectorAll('input,textarea')].find(i => {{ const l = i.id && document.querySelector('label[for="' + i.id + '"]'); return l && l.innerText.replace(/\\*/g,'').trim().startsWith({json.dumps(label)}); }}) || null; }})()"""


def _click_el(expr, dx=None):
    js(f"({expr}).scrollIntoView({{block:'center'}})")
    time.sleep(0.3)
    x, y = js(f"(() => {{ const r = ({expr}).getBoundingClientRect(); return [r.x + {dx if dx is not None else 'r.width/2'}, r.y + r.height/2]; }})()")
    click_at_xy(x, y)
    time.sleep(0.3)


def wd_type(name, label, value):
    e = _field(name, label)
    if not js(f"!!{e}"):
        return f"no field {name}/{label}"
    _click_el(e, 20)
    js(f"(() => {{ const i = {e}; i.select && i.select(); }})()")
    press_key("Delete")
    if value:
        paras = str(value).split("\n")
        for k, p in enumerate(paras):
            if p:
                cdp("Input.insertText", text=p)
            if k < len(paras) - 1:
                press_key("Enter")  # textarea newline
    press_key("Tab")
    time.sleep(0.4)
    return (js(f"({e}) && ({e}).value") or "")[:40]


def wd_date(name, idx, mm, yyyy):
    """idx 0 = De/From, 1 = Até/To. Month/Year spinbutton inputs inside the block, in order."""
    sel = f"[...({_sec(name)}).querySelectorAll('input')].filter(i => /Month|Year|Mês|Ano/i.test(i.getAttribute('aria-label')||'') && i.getBoundingClientRect().height > 0)"
    n = js(f"{sel}.length") or 0
    parts = ([mm, yyyy] if mm else [yyyy])
    base = idx * (2 if mm else 1)
    if base + len(parts) > n:
        return f"no date inputs ({n})"
    for k, v in enumerate(parts):
        el = f"{sel}[{base + k}]"
        _click_el(el, 8)
        cdp("Input.insertText", text=str(v))
        time.sleep(0.3)
    press_key("Tab")
    return js(f"{sel}.slice({base}, {base + len(parts)}).map(i => i.value).join('/')")


def wd_check(name, label, want=True):
    e = f"""[...({_sec(name)}).querySelectorAll('input[type=checkbox]')].find(i => {{ const l = document.querySelector('label[for="' + i.id + '"]'); return l && l.innerText.trim().startsWith({json.dumps(label)}); }})"""
    if not js(f"!!({e})"):
        return "no checkbox " + label
    if bool(js(f"({e}).checked")) != want:
        _click_el(e)
    return js(f"({e}).checked")


def wd_delete(name):
    b = f"[...({_sec(name)}).querySelectorAll('button')].find(b => /^(Excluir|Delete)$/.test((b.innerText||'').trim()))"
    if not js(f"!!({b})"):
        return "no delete " + name
    _click_el(b)
    time.sleep(1.5)
    return "deleted " + name


def wd_select(label_part, option, name=None):
    """button[aria-haspopup=listbox] whose aria-label contains label_part (optionally inside block `name`)."""
    root = f"({_sec(name)})" if name else "document"
    b = f"[...{root}.querySelectorAll('button[aria-haspopup=listbox]')].filter(b => b.getBoundingClientRect().height > 0 && (b.getAttribute('aria-label')||'').includes({json.dumps(label_part)}))[0]"
    if not js(f"!!({b})"):
        return "no select " + label_part
    _click_el(b)
    time.sleep(1)
    # click the option element of the OPEN listbox (click_text hit the same word shown as another block's value)
    lo = f"[...document.querySelectorAll('[role=listbox] [role=option], ul[role=listbox] li')].filter(o => o.getBoundingClientRect().height > 0 && !o.closest('[data-automation-id*=selectedItem]'))"
    opts = js(f"{lo}.map(o => o.innerText.trim())") or []
    o = next((t for t in opts if t == option), None) or next((t for t in opts if option.lower() in t.lower()), None)
    if not o:
        press_key("Escape")
        return f"no option {option}: {opts[-10:]}"
    _click_el(f"{lo}.filter(o => o.innerText.trim() === {json.dumps(o)}).pop()")
    time.sleep(0.8)
    return label_part + " -> " + o


def wd_prompt(name, label, typed, option):
    """Workday prompt (search box + list): type, Enter, click the option."""
    e = _field(name, label) if name else f"[...document.querySelectorAll('input')].find(i => {{ const l = document.querySelector('label[for=\"' + i.id + '\"]'); return l && l.innerText.includes({json.dumps(label)}); }})"
    if not js(f"!!({e})"):
        return "no prompt " + label
    _click_el(e, 20)
    js(f"(() => {{ const i = ({e}); i.select && i.select(); }})()")
    press_key("Delete")
    cdp("Input.insertText", text=typed)
    press_key("Enter")
    time.sleep(2.5)
    # NOTE: Enter only searches; a query with no match shows the FULL list (looks like results). Never click blindly.
    opts = js("[...document.querySelectorAll('[role=option]')].filter(o => o.getBoundingClientRect().height > 0).map(o => o.innerText.trim())") or []
    o = next((t for t in opts if t.strip() == option), None) or next((t for t in opts if option.lower() in t.lower()), None)
    if not o:
        press_key("Escape")
        return f"no option {option}: {opts[:10]}"
    click_text(o)
    time.sleep(1)
    press_key("Escape")
    return label + " -> " + o


def wd_experiences(lang="pt"):
    """Rewrite blocks 'Experiência profissional 1..N' with our experiences (newest first); delete extra blocks."""
    exps = P["exp"][lang]
    texts = [e["desc"] for e in exps]
    head = "Experiência profissional" if lang == "pt" else "Work Experience"
    n_blocks = js(f"[...document.querySelectorAll('h3,h4,h5,legend,div,span')].filter(e => e.children.length === 0 && /^{head} \\d+$/.test((e.textContent||'').trim())).length")
    for k in range(n_blocks, len(exps), -1):  # delete from the end
        print("  ", wd_delete(f"{head} {k}"))
    for i, e in enumerate(exps):
        name = f"{head} {i + 1}"
        if not js(f"!!{_sec(name)}"):
            print("   missing block", name, "(use 'Adicionar' first)")
            continue
        r = [wd_type(name, "Título do cargo" if lang == "pt" else "Job Title", e["cargo"] if "cargo" in e else e["title"]),
             wd_type(name, "Empresa" if lang == "pt" else "Company", e["empresa"] if "empresa" in e else e["company"]),
             wd_type(name, "Local" if lang == "pt" else "Location", "Rio de Janeiro")]
        cur = not e.get("fim")
        wd_check(name, "Trabalhando aqui" if lang == "pt" else "I currently work here", cur)
        ini = e["inicio"]
        r.append(wd_date(name, 0, ini[3:5], ini[6:]))
        if not cur:
            r.append(wd_date(name, 1, e["fim"][3:5], e["fim"][6:]))
        r.append(f"desc {len(wd_type(name, 'Descrição da função' if lang == 'pt' else 'Role Description', texts[i]) or '')}")
        print("  ", name, "|", " | ".join(str(x) for x in r))
