# TOTVS RH Atração de Talentos (centraldocandidato.totvs.app). Learned on Conversion, 2026-11-17.
# Login: Google SSO (ap.py google). The application page lists sections; each opens with its pencil (PO-BUTTON next
# to the title). Saves often show a stale toast "Ocorreu um erro, tente novamente mais tarde": judge by the section
# badge ("Preenchido") instead, and retry the save once if the edit page stays open.
# Rich text boxes (Carta de apresentação, Descrição das atividades) are contenteditable DIVs: click, insertText per
# paragraph, Enter between paragraphs. Phones: digits only, the mask is (DD) NNNNN-NNNN; Telefone = landline (empty).
ADAPTER = "totvs"


def tv_pencil(title):
    code = f"""(() => {{
      const t = [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && (e.textContent||'').trim() === {json.dumps(title)} && e.getBoundingClientRect().height > 0)[0];
      if (!t) return null; let box = t;
      for (let k = 0; k < 6 && box; k++) {{ box = box.parentElement; const c = [...box.querySelectorAll('po-button, button')].filter(x => x.getBoundingClientRect().height > 0);
        if (c.length) {{ c[0].scrollIntoView({{block:'center'}}); const r = c[0].getBoundingClientRect(); return [r.x + r.width/2, r.y + r.height/2]; }} }}
      return null; }})()"""
    if not js(code):
        return False
    x, y = js(code)
    click_at_xy(x, y)
    time.sleep(3)
    return True


def tv_rich(text, which=0):
    """which=0: the first editor (add form); -1: the last (an inline 'Editar' form opens its own editor below).
    The add-form editor keeps stale DOM text after 'Inserir' (the model is reset, typing then does not register:
    4 of 6 experiences saved without description on Conversion) -> always select-all + Delete first."""
    e = f"[...document.querySelectorAll('[contenteditable=true]')].filter(x => x.getBoundingClientRect().height > 0).at({which})"
    js(f"({e}).scrollIntoView({{block:'center'}})")
    time.sleep(0.4)
    x, y = js(f"(() => {{ const r = ({e}).getBoundingClientRect(); return [r.x + 20, r.y + 15]; }})()")
    click_at_xy(x, y)
    time.sleep(0.3)
    # select the old content with a DOM range (press_key('a', modifiers=2) typed a literal 'a'), then Delete
    js(f"(() => {{ const el = ({e}); const r = document.createRange(); r.selectNodeContents(el); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }})()")
    press_key("Delete")
    time.sleep(0.3)
    paras = text.strip().split("\n")
    for i, p in enumerate(paras):
        if p:
            cdp("Input.insertText", text=p)
        if i < len(paras) - 1:
            press_key("Enter")
    press_key("End")  # the editor syncs its form model on KEY events only: single-paragraph texts saved empty without this
    time.sleep(0.8)
    return len(js(f"({e}).innerText") or "")


def tv_click_text(txt):
    e = f"[...document.querySelectorAll('*')].filter(e => e.getBoundingClientRect().height > 0 && e.children.length === 0 && (e.textContent||'').trim() === {json.dumps(txt)})[0]"
    if not js(f"!!({e})"):
        return False
    js(f"({e}).scrollIntoView({{block:'center'}})")
    time.sleep(0.3)
    x, y = js(f"(() => {{ const r = ({e}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(1)
    return True


def _by_label(rx):
    js(DEEP)
    return next((f for f in scan() if re.search(rx, norm(f["label"]))), None)


def tv_add_experiences(start=0):
    """Experiências profissionais edit page: add EXPERIENCES_PT[start:] one by one ('Inserir experiência')."""
    texts = [e["desc"] for e in P["exp"]["pt"]]
    for i, e in enumerate(P["exp"]["pt"][start:], start):
        mmY = lambda d: d[3:] if d else ""  # dd/mm/yyyy -> mm/yyyy; the field mask decides, readback shows it
        for rx, v in ((r"nome da empresa", e["empresa"]), (r"nome do cargo", e["cargo"])):
            set_text(_by_label(rx)["id"], v)
        f = _by_label(r"data de inicio")
        v1 = set_text(f["id"], e["inicio"])
        if not e.get("fim"):
            tv_click_text("Trabalho aqui atualmente")
            v2 = "atual"
        else:
            v2 = set_text(_by_label(r"data de termino")["id"], e["fim"])
        n = tv_rich(texts[i])
        tv_click_text("Inserir experiência")
        time.sleep(3)
        print(f"  exp {i}: {e['empresa'][:30]} | {e['cargo'][:30]} | {v1} - {v2} | desc {n} chars")


def tv_edit_desc(card_text, desc):
    """Experience card (found by company or title text) -> Editar -> description in the inline editor -> Salvar edição."""
    code = f"""(() => {{ const t=[...document.querySelectorAll('*')].filter(e=>e.children.length===0 && (e.textContent||'').trim()==={json.dumps(card_text)}).pop();
      let b=t; for(let k=0;k<8&&b;k++){{ b=b.parentElement; const c=[...b.querySelectorAll('button[aria-label="Editar experiência profissional"]')];
        if(c.length){{ c[0].scrollIntoView({{block:'center'}}); const r=c[0].getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; }} }} return null; }})()"""
    if not js(code):
        return "no card " + card_text
    x, y = js(code)
    click_at_xy(x, y)
    time.sleep(3)
    n = tv_rich(desc, -1)
    tv_click_text("Salvar edição")
    time.sleep(3)
    return f"{card_text[:30]}: typed {n}"
