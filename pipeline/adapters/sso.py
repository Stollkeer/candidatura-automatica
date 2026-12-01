# Google SSO for any ATS, with the candidate's Gmail (only if the candidate OK'd account creation).
# Click the site's "Sign in with Google" first (act/click), then run `ap.py google`. Works for a popup or the same tab:
# account chooser -> pick the address; consent screen ("Fazer login no serviço X") -> Continuar. Returns to the ATS tab.
import time

SSO_EMAIL = P["email"]


def _google_tab():
    return next((t for t in list_tabs() if "accounts.google.com" in t["url"]), None)


def _click_leaf(text, tags="*"):
    e = (f"[...document.querySelectorAll('{tags}')].filter(e => e.getBoundingClientRect().height > 0 && "
         f"(e.textContent||'').trim().toLowerCase() === {json.dumps(text.lower())}).pop()")
    if not js(f"!!({e})"):
        return False
    # small popups put the consent buttons below the viewport: scroll first; if the page stays, focus + Enter
    js(f"({e}).scrollIntoView({{block:'center'}})")
    time.sleep(0.5)
    x, y = js(f"(() => {{ const r = ({e}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    href = js("location.href")
    click_at_xy(x, y)
    time.sleep(3)
    try:
        if js("location.href") == href and js(f"!!({e})"):
            js(f"({e}).focus()")
            press_key("Enter")
    except Exception:  # popup closed after the click: success
        pass
    return True


def google_sso(origin_hint=""):
    start = current_tab() if "current_tab" in globals() else None
    for step in range(6):
        g = _google_tab()
        if not g:
            break
        switch_tab(g["targetId"], activate=True)
        time.sleep(2)
        txt = js("document.body.innerText") or ""
        if "Escolha uma conta" in txt or "Choose an account" in txt:
            _click_leaf(SSO_EMAIL)
            print("  google: picked " + SSO_EMAIL)
        elif "Continuar" in txt or "Continue" in txt:
            _click_leaf("Continuar", "button") or _click_leaf("Continue", "button")
            print("  google: consent -> Continuar")
        elif "senha" in txt.lower() or "password" in txt.lower():
            print("  google: asks for a PASSWORD -> user")
            return
        else:
            print("  google: unknown screen: " + txt[:200].replace("\n", " "))
            return
        time.sleep(6)
    tabs = [t for t in list_tabs() if not t["url"].startswith("chrome") and "linkedin.com" not in t["url"].split("?")[0]]
    back = next((t for t in tabs if origin_hint and origin_hint in t["url"]), None) or next(
        (t for t in tabs if start and t["targetId"] == start["targetId"]), None) or (tabs[-1] if tabs else None)
    if back:
        switch_tab(back["targetId"], activate=True)
        time.sleep(3)
    print("  back on: " + js("location.href")[:120])
