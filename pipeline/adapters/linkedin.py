# LinkedIn Easy Apply (modal <dialog> in a shadow root). Learned on TIM, 2026-11-16.
# Pages: contact (pre-filled) -> resume picker (cards with radios, labels are just 'on') -> questions -> review.
# Resume: pick the uploaded card by file name; uploading opens a native file chooser, so we never click "Carregar".
ADAPTER = "linkedin"
LI_RESUME = {k: os.path.basename(v) for k, v in P["resume"].items()}  # the copies stored on LinkedIn are old: pick only the current file name
LI_DLG = "window.__deep.all().find(e => e.tagName === 'DIALOG' && e.getBoundingClientRect().height > 200)"


def li_resume(ctx):
    name = LI_RESUME[ctx["lang"]]
    r = f"""(() => {{ const d = {LI_DLG}; if (!d) return null;
      return [...d.querySelectorAll('input[type=radio]')].find(x => {{ let c = x.parentElement;
        for (let k = 0; k < 5 && c && !(c.innerText||'').includes('.pdf'); k++) c = c.parentElement;
        return c && (c.innerText||'').includes({json.dumps(name)}); }}); }})()"""
    if not js(f"!!{r}"):
        return "resume card not found: " + name
    if not js(f"{r}.checked"):
        x, y = js(f"(() => {{ const e = {r}; const t = e.closest('label') || e.parentElement; t.scrollIntoView({{block:'center'}}); const b = t.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }})()")
        click_at_xy(x, y)
        time.sleep(1)
    return f"resume {name}: checked={js(f'{r}.checked')}"


def li_page():
    return js(f"(() => {{ const d = {LI_DLG}; const m = d && d.innerText.match(/(\d+) de (\d+) p[aá]gina|page (\d+) of (\d+)/i); return m ? m[0] : ''; }})()")


LI_NEXT = r"^(avançar|next|continuar|continue|avaliar|revisar|review)$"
LI_SEND = r"^(enviar candidatura|submit application)$"


def li_btn(rx):
    return f"""(() => {{ const d = {LI_DLG}; return d ? [...d.querySelectorAll('button')].find(b => b.getBoundingClientRect().height > 0 &&
      new RegExp({json.dumps(rx)}, 'i').test((b.innerText||'').trim())) : null; }})()"""


def li_open():
    if js(f"!!({LI_DLG})"):
        return True
    press_key("Escape")  # a focused search box opens a suggestions dropdown that hides the page
    js("document.activeElement && document.activeElement.blur()")
    b = "[...document.querySelectorAll('button')].find(e => e.getBoundingClientRect().height > 0 && /Candidatura simplificada|Easy Apply/.test(e.textContent||''))"
    if not js(f"!!({b})"):
        return False
    js(f"({b}).scrollIntoView({{block:'center'}})")
    time.sleep(0.5)
    x, y = js(f"(() => {{ const r = ({b}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    click_at_xy(x, y)
    time.sleep(4)
    return js(f"!!({LI_DLG})")


def li_run(args, ctx):
    """Open Easy Apply and walk the pages: resume card, generic fill, Next; stop on unknowns or at the review page."""
    if not li_open():
        print("  no Easy Apply modal")
        return
    for _ in range(10):
        page = li_page()
        if js(f"!!({li_btn(LI_SEND)})"):
            fol = f"""[...({LI_DLG}).querySelectorAll('input[type=checkbox]')].find(c => {{ const l = c.id && c.getRootNode().querySelector('label[for="' + c.id + '"]');
              return /siga a empresa|follow/i.test((l && l.innerText) || (c.parentElement && c.parentElement.innerText) || ''); }})"""
            if js(f"!!({fol}) && ({fol}).checked"):  # marketing: user rule leaves it unticked
                lab = f"(({fol}).id && ({fol}).getRootNode().querySelector('label[for=\"' + ({fol}).id + '\"]')) || ({fol})"
                js(f"({lab}).scrollIntoView({{block:'center'}})")
                time.sleep(0.4)
                x, y = js(f"(() => {{ const r = ({lab}).getBoundingClientRect(); return [r.x + 10, r.y + r.height / 2]; }})()")
                click_at_xy(x, y)
                time.sleep(0.8)
                print(f"  follow-company unticked: {not js(f'({fol}).checked')}")
            txt =js(f"({LI_DLG}).innerText.split(String.fromCharCode(10)).map(s => s.trim()).filter(Boolean).slice(3, 60).join(' | ')")
            print(f"  REVIEW ({page}): {txt[:1500]}")
            print("  READY: run submit after checking the review.")
            return
        if js(f"({LI_DLG}).innerText.includes('.pdf')"):
            print(f"  {page}: {li_resume(ctx)}")
        else:
            print(f"  {page}:")
            if generic_fill(args, ctx):
                print("  STOP: answer the questions above (ap.py answer / act), then run fill again.")
                return
        nb = li_btn(LI_NEXT)
        if not js(f"!!({nb})"):
            print("  no Next button; snap to inspect")
            return
        js(f"({nb}).scrollIntoView({{block:'center'}})")  # long pages (resume list) push the footer off-screen
        time.sleep(0.6)
        x, y = js(f"(() => {{ const r = ({nb}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
        click_at_xy(x, y)
        time.sleep(3)
        if li_page() == page and not js(f"!!({li_btn(LI_SEND)})"):
            err = js(f"[...({LI_DLG}).querySelectorAll('[role=alert], [class*=error]')].map(e => e.innerText.trim()).filter(Boolean).slice(0, 4)")
            print(f"  STUCK on {page}: " + (" | ".join(err) if err else "no error text; snap to inspect"))
            return


def li_login():
    """LinkedIn signed out (seen 2026-11-17 mid-submit). E-mail + password from AP_LI_PW (Credential Manager
    'autoapply-linkedin'); never the Google one-tap (it offers another person's account). Stops on any checkpoint."""
    goto_url("https://www.linkedin.com/login")
    wait_for_load()
    time.sleep(4)
    em = "document.querySelector('#username, input[name=session_key]')"
    pw = "document.querySelector('#password, input[type=password]')"
    if not js(f"!!{pw}"):
        return "no login form: " + js("location.href")[:90]
    if js(f"!!{em} && {em}.getBoundingClientRect().height > 0"):
        js(f"(() => {{ const e = {em}; e.focus(); e.select(); }})()")
        press_key("Delete")
        cdp("Input.insertText", text=P.get("login_email") or P["email"])
    js(f"{pw}.focus()")
    cdp("Input.insertText", text=os.environ.get("AP_LI_PW", ""))
    press_key("Enter")
    time.sleep(10)
    url = js("location.href")
    if "checkpoint" in url or "challenge" in url:
        return "CHECKPOINT (verification needed from the user): " + url[:90]
    return "login -> " + url[:90]
